#!/usr/bin/env python3
"""Tetingkap FaqehOS: memaparkan satu paparan shell (WebKitGTK). Setiap app = satu tetingkap (muncul pada taskbar).

Semua tetingkap OPAK (tiada tetingkap lutsinar skrin penuh, kerana ia menyebabkan serpihan dan skrin gelap dalam VM).
  background : desktop di belakang semua tetingkap (gtk-layer-shell)
  popup      : menu mula / kuasa / tetapan pantas / menu klik kanan (lapisan atas, SAIZ TETAP melalui size_request)
  normal     : tetingkap biasa
Jika layer-shell gagal, faqehos-ui memulakan semula dengan FAQEHOS_NO_LAYER=1 (tetingkap biasa tanpa bingkai).
"""
import argparse, json, os, socket, sys, time
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, Gdk, WebKit2, GLib
try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):
    GtkLayerShell = None

DEFAULTS = {  # paparan: (tajuk, lebar, tinggi, mod)
    "desktop": ("FaqehOS Desktop", 1280, 800, "background"), "start": ("Menu Mula", 620, 700, "popup-left"),
    "power": ("Kuasa", 340, 330, "popup-center"), "ctxmenu": ("Menu", 290, 340, "popup-left"),
    "quick": ("Tetapan pantas", 400, 560, "popup-right"),
    "files": ("Fail", 980, 640, "normal"), "store": ("Faqeh Store", 1000, 680, "normal"), "myapps": ("My Faqeh App", 980, 680, "normal"),
    "settings": ("Tetapan", 1000, 700, "normal"), "taskmgr": ("Pengurus Tugas", 760, 600, "normal"), "hello": ("Faqeh Hello", 720, 520, "normal"),
    "app": ("App", 900, 640, "normal"),
}
ap = argparse.ArgumentParser()
ap.add_argument("--view", default="desktop"); ap.add_argument("--id", default=""); ap.add_argument("--page", default="")
ap.add_argument("--title"); ap.add_argument("--appid"); ap.add_argument("--anchor", default="left")
ap.add_argument("--intro", action="store_true"); ap.add_argument("--fullscreen", action="store_true")
a = ap.parse_args()
title, W, H, mode = DEFAULTS.get(a.view, DEFAULTS["files"])
title = a.title or title
if mode == "popup-left" and a.anchor == "right":
    mode = "popup-right"
GLib.set_prgname(a.appid or "faqehos-" + a.view)
GLib.set_application_name("FaqehOS")

def pref(k, d):
    try:
        return json.load(open(os.path.expanduser("~/.config/faqehos/prefs.json"))).get(k, d)
    except (OSError, ValueError):
        return d

tok = os.path.join(os.environ.get("XDG_RUNTIME_DIR", os.path.expanduser("~/.config/faqehos")), "faqehos.token")
for _ in range(150):  # tunggu servis (maks ~15 saat)
    try:
        if os.path.exists(tok) and time.time() - os.path.getmtime(tok) < 86400:
            socket.create_connection(("127.0.0.1", 7878), timeout=0.3).close()
            break
    except OSError:
        pass
    time.sleep(0.1)
token = open(tok).read().strip()

win = Gtk.Window(title=title)
popup = mode.startswith("popup")
layer = GtkLayerShell is not None and not os.environ.get("FAQEHOS_NO_LAYER") and mode != "normal" and GtkLayerShell.is_supported()
if popup:
    win.set_size_request(W, H)          # PENTING: layer-shell memerlukan saiz sebenar; tanpanya pemampat menamatkan klien (ralat protokol)
    win.set_default_size(W, H)
elif mode == "normal":
    win.set_default_size(W, H)
if layer:
    L = GtkLayerShell
    L.init_for_window(win)
    if mode == "background":
        L.set_layer(win, L.Layer.BACKGROUND)
        for edge in (L.Edge.TOP, L.Edge.BOTTOM, L.Edge.LEFT, L.Edge.RIGHT):
            L.set_anchor(win, edge, True)
        L.set_exclusive_zone(win, -1)
        L.set_keyboard_mode(win, L.KeyboardMode.ON_DEMAND)
    else:
        L.set_layer(win, L.Layer.OVERLAY)
        L.set_keyboard_mode(win, L.KeyboardMode.EXCLUSIVE)
        if mode in ("popup-left", "popup-right"):
            vert = L.Edge.TOP if pref("taskbar_pos", "bottom") == "top" else L.Edge.BOTTOM
            side = L.Edge.LEFT if mode == "popup-left" else L.Edge.RIGHT
            L.set_anchor(win, vert, True); L.set_anchor(win, side, True)
            L.set_margin(win, vert, 58); L.set_margin(win, side, 8)
elif mode == "background":
    win.set_decorated(False); win.maximize()
elif popup:
    # sandaran: tetingkap biasa tanpa bingkai, sentiasa di atas, tutup apabila hilang fokus (peraturan labwc: appid faqehos-*)
    win.set_decorated(False); win.set_skip_taskbar_hint(True); win.set_keep_above(True); win.set_position(Gtk.WindowPosition.CENTER)
    st = {"in": False}
    win.connect("focus-in-event", lambda *_: st.__setitem__("in", True) or False)
    def _out(*_):
        if st["in"]:
            GLib.timeout_add(250, lambda: (Gtk.main_quit() if not win.is_active() else None) or False)
        return False
    win.connect("focus-out-event", _out)
if a.fullscreen:
    win.fullscreen()

view = WebKit2.WebView()
view.set_background_color(Gdk.RGBA(0.02, 0.09, 0.11, 1))
view.get_settings().set_property("enable-developer-extras", False)
if popup:
    view.set_size_request(W, H)
q = f"view={a.view}&t={token}" + (f"&id={a.id}" if a.id else "") + (f"&page={a.page}" if a.page else "") + ("&intro=1" if a.intro else "")
view.load_uri("http://127.0.0.1:7878/shell/index.html?" + q)
view.connect("notify::title", lambda v, _p: Gtk.main_quit() if v.get_title() == "faqehos:close" else None)
win.add(view)
win.connect("destroy", Gtk.main_quit)
win.show_all()
Gtk.main()
