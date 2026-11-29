"""FaqehOS: sambungan peranti: masa/zon waktu, Wi-Fi/hotspot/SIM (NetworkManager+ModemManager), Bluetooth (BlueZ), printer (CUPS), tetapan pantas."""
import re, json, subprocess, socket, time, urllib.request, urllib.error
from fileops import FMError

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")
_zones_cache = []


def _run(cmd, inp=None, timeout=30, missing="Alat tidak dipasang"):
    try:
        return subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise FMError(503, f"{missing} ({cmd[0]})")
    except subprocess.TimeoutExpired:
        raise FMError(504, f"{cmd[0]} tamat masa")


def _split(line):
    return [x.replace("\\:", ":") for x in re.split(r"(?<!\\):", line)]


def _kv(text):
    d = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1); d[k.strip()] = v.strip()
    return d


# ------------------------------------------------------------ masa dan zon waktu
def time_status():
    r = _run(["timedatectl", "show"], timeout=8, missing="timedatectl tidak tersedia")
    d = _kv(r.stdout)
    return {"timezone": d.get("Timezone", ""), "ntp": d.get("NTP") == "yes", "ntp_sync": d.get("NTPSynchronized") == "yes", "can_ntp": d.get("CanNTP") == "yes",
            "now": time.strftime("%Y-%m-%d %H:%M:%S"), "offset": time.strftime("%z")}


def time_zones():
    global _zones_cache
    if not _zones_cache:
        r = _run(["timedatectl", "list-timezones"], timeout=8, missing="timedatectl tidak tersedia")
        _zones_cache = [z for z in r.stdout.split() if re.fullmatch(r"[A-Za-z0-9_+./-]+", z)]
    return _zones_cache


def time_set(b):
    done = []
    if b.get("timezone"):
        tz = str(b["timezone"])
        if tz not in time_zones():
            raise FMError(400, "Zon waktu tidak sah")
        r = _run(["timedatectl", "set-timezone", tz]); _chk(r); done.append("timezone")
    if "ntp" in b:
        r = _run(["timedatectl", "set-ntp", "true" if b["ntp"] else "false"]); _chk(r); done.append("ntp")
    if b.get("datetime"):
        dt = str(b["datetime"]).strip().replace("T", " ")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?", dt):
            raise FMError(400, "Format tarikh/masa tidak sah (YYYY-MM-DD HH:MM)")
        if time_status()["ntp"]:
            raise FMError(409, "Matikan penyegerakan masa automatik dahulu untuk menetapkan masa secara manual")
        r = _run(["timedatectl", "set-time", dt]); _chk(r); done.append("datetime")
    return {"ok": True, "done": done, **time_status()}


def _chk(r):
    if r.returncode:
        raise FMError(500, (r.stderr or r.stdout).strip().splitlines()[-1][:200] if (r.stderr or r.stdout).strip() else "Gagal")


def time_autodetect():
    zones = set(time_zones())
    for url in ("https://ipapi.co/timezone/", "https://ipinfo.io/timezone"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "FaqehOS"})
            with urllib.request.urlopen(req, timeout=8) as r:
                tz = r.read(100).decode().strip()
            if tz in zones:
                return {"timezone": tz, "source": url.split("/")[2]}
        except (OSError, urllib.error.URLError):
            continue
    raise FMError(502, "Tidak dapat mengesan zon waktu (tiada internet atau perkhidmatan tidak tersedia)")


def autotz_tick(enabled):
    """Dipanggil berkala: jika diaktifkan dan zon waktu berbeza, tetapkan zon baharu."""
    if not enabled:
        return None
    try:
        d = time_autodetect()
        if d["timezone"] != time_status()["timezone"]:
            time_set({"timezone": d["timezone"]})
            return d["timezone"]
    except FMError:
        pass
    return None


# ------------------------------------------------------------ Wi-Fi, hotspot, SIM
def radio_status():
    r = _run(["nmcli", "-t", "-f", "WIFI,WWAN", "radio"], timeout=6, missing="NetworkManager tidak dipasang")
    p = (r.stdout.strip().splitlines() or ["enabled:enabled"])[0].split(":") + ["", ""]
    return {"wifi": p[0] == "enabled", "wwan": p[1] == "enabled"}


def radio_set(kind, on):
    if kind not in ("wifi", "wwan"):
        raise FMError(400, "Jenis radio tidak sah")
    r = _run(["nmcli", "radio", kind, "on" if on else "off"], timeout=10, missing="NetworkManager tidak dipasang"); _chk(r)
    return radio_status()


def _wifi_dev():
    r = _run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE", "dev"], timeout=6, missing="NetworkManager tidak dipasang")
    for line in r.stdout.splitlines():
        d, t, s = (_split(line) + ["", "", ""])[:3]
        if t == "wifi":
            return d, s
    return None, None


def hotspot_status():
    dev, state = _wifi_dev()
    if not dev:
        return {"available": False, "active": False, "reason": "Tiada adaptor Wi-Fi dikesan"}
    ap = _run(["nmcli", "-t", "-f", "WIFI-PROPERTIES.AP", "dev", "show", dev], timeout=6).stdout
    can_ap = "yes" in ap.lower()
    act = _run(["nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "connection", "show", "--active"], timeout=6).stdout
    active = any(_split(l)[:1] == ["FaqehOS-Hotspot"] for l in act.splitlines())
    return {"available": can_ap, "active": active, "device": dev, "reason": "" if can_ap else "Adaptor Wi-Fi tidak menyokong mod hotspot (AP)"}


def hotspot_start(ssid, password):
    ssid, password = str(ssid or "").strip(), str(password or "")
    if not ssid or len(ssid) > 32 or "\n" in ssid:
        raise FMError(400, "Nama hotspot (SSID) tidak sah")
    if not (8 <= len(password) <= 63) or "\n" in password:
        raise FMError(400, "Kata laluan hotspot mestilah 8 hingga 63 aksara")
    st = hotspot_status()
    if not st["available"]:
        raise FMError(409, st["reason"])
    _run(["nmcli", "connection", "delete", "FaqehOS-Hotspot"], timeout=10)
    r = _run(["nmcli", "dev", "wifi", "hotspot", "ifname", st["device"], "con-name", "FaqehOS-Hotspot", "ssid", ssid, "password", password], timeout=40)
    if r.returncode:
        raise FMError(500, "Gagal memulakan hotspot: " + ((r.stderr or r.stdout).strip().splitlines() or [""])[-1][:160])
    return hotspot_status()


def hotspot_stop():
    _run(["nmcli", "connection", "down", "FaqehOS-Hotspot"], timeout=15)
    return hotspot_status()


def parse_mmcli(text):
    return _kv(text)


def sim_status():
    try:
        r = _run(["mmcli", "-L", "-K"], timeout=8, missing="ModemManager tidak dipasang")
    except FMError as e:
        return {"available": False, "reason": str(e)}
    d = _kv(r.stdout)
    n = int(d.get("modem-list.length", "0") or 0)
    if not n:
        return {"available": False, "reason": "Tiada modem SIM dikesan (peranti ini mungkin tiada modem mudah alih atau dongle USB)."}
    path = d.get("modem-list.value[1]", "")
    idx = path.rsplit("/", 1)[-1]
    m = parse_mmcli(_run(["mmcli", "-m", idx, "-K"], timeout=10).stdout)
    state = m.get("modem.generic.state", "")
    return {"available": True, "index": idx, "state": state, "signal": int(m.get("modem.generic.signal-quality.value", "0") or 0),
            "operator": m.get("modem.3gpp.operator-name", ""), "locked": m.get("modem.generic.unlock-required", "--") not in ("--", "", "none"),
            "sim": m.get("modem.generic.sim", ""), "tech": m.get("modem.generic.access-technologies.value[1]", ""), "wwan": radio_status()["wwan"],
            "connected": state == "connected"}


def sim_connect(apn, pin):
    st = sim_status()
    if not st["available"]:
        raise FMError(409, st.get("reason", "Tiada modem SIM"))
    apn, pin = str(apn or "").strip(), str(pin or "").strip()
    if apn and not re.fullmatch(r"[A-Za-z0-9._-]{1,63}", apn):
        raise FMError(400, "APN tidak sah")
    if pin:
        if not re.fullmatch(r"\d{4,8}", pin):
            raise FMError(400, "PIN SIM tidak sah")
        if st["sim"]:
            r = _run(["mmcli", "-i", st["sim"].rsplit("/", 1)[-1], "--pin=" + pin], timeout=20)
            if r.returncode:
                raise FMError(400, "PIN SIM ditolak (berhati-hati: terlalu banyak percubaan akan mengunci SIM)")
    radio_set("wwan", True)
    _run(["nmcli", "connection", "delete", "FaqehOS-Mobile"], timeout=10)
    add = ["nmcli", "connection", "add", "type", "gsm", "ifname", "*", "con-name", "FaqehOS-Mobile", "connection.autoconnect", "no"] + (["apn", apn] if apn else [])
    r = _run(add, timeout=20); _chk(r)
    r = _run(["nmcli", "connection", "up", "FaqehOS-Mobile"], timeout=60)
    if r.returncode:
        raise FMError(502, "Gagal bersambung" + ("" if apn else " (cuba isi APN pembekal anda)") + ": " + ((r.stderr or r.stdout).strip().splitlines() or [""])[-1][:140])
    return sim_status()


def sim_disconnect():
    _run(["nmcli", "connection", "down", "FaqehOS-Mobile"], timeout=15)
    return sim_status()


# ------------------------------------------------------------ Bluetooth
MAC = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$", re.I)


def _bt(cmds, timeout=30):
    r = _run(["bluetoothctl"], inp="\n".join(cmds) + "\nquit\n", timeout=timeout, missing="BlueZ tidak dipasang")
    return ANSI.sub("", r.stdout)


def parse_devices(text):
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s*Device\s+((?:[0-9A-F]{2}:){5}[0-9A-F]{2})\s+(.*)$", line.strip(), re.I)
        if m:
            out.append({"mac": m.group(1).upper(), "name": m.group(2).strip()})
    return out


def bt_status():
    show = _bt(["show"], timeout=10)
    if "No default controller" in show or "Controller" not in show:
        return {"available": False, "powered": False, "devices": [], "reason": "Tiada adaptor Bluetooth dikesan"}
    powered = re.search(r"Powered:\s*yes", show) is not None
    allv = parse_devices(_bt(["devices"], timeout=10))
    paired = {d["mac"] for d in parse_devices(_bt(["devices Paired"], timeout=10))}
    conn = {d["mac"] for d in parse_devices(_bt(["devices Connected"], timeout=10))}
    for d in allv:
        d["paired"] = d["mac"] in paired; d["connected"] = d["mac"] in conn
    return {"available": True, "powered": powered, "devices": sorted(allv, key=lambda d: (not d["connected"], not d["paired"], d["name"])), "reason": ""}


def bt_power(on):
    _run(["rfkill", "unblock", "bluetooth"], timeout=5)
    out = _bt(["power on" if on else "power off"], timeout=10)
    if "Failed" in out:
        raise FMError(500, "Gagal menukar kuasa Bluetooth: " + out.strip().splitlines()[-1][:120])
    return bt_status()


def bt_scan(seconds=8):
    r = _run(["bluetoothctl", "--timeout", str(int(seconds)), "scan", "on"], timeout=seconds + 10, missing="BlueZ tidak dipasang")
    return bt_status()


def bt_action(mac, action):
    mac = str(mac or "")
    if not MAC.match(mac):
        raise FMError(400, "Alamat Bluetooth tidak sah")
    cmds = {"pair": ["agent on", "default-agent", f"pair {mac}", f"trust {mac}", f"connect {mac}"], "connect": [f"connect {mac}"], "disconnect": [f"disconnect {mac}"],
            "remove": [f"remove {mac}"]}.get(action)
    if not cmds:
        raise FMError(400, "Tindakan tidak sah")
    out = _bt(cmds, timeout=50)
    ok = ("successful" in out.lower()) or ("Connection successful" in out) or ("Device has been removed" in out) or ("Pairing successful" in out)
    if not ok and "Failed" in out:
        line = [l for l in out.splitlines() if "Failed" in l][-1]
        hint = " (papan kekunci mungkin memerlukan kod PIN; ini belum disokong)" if action == "pair" and "AuthenticationFailed" in out else ""
        raise FMError(502, line.strip()[:140] + hint)
    return bt_status()


# ------------------------------------------------------------ printer (CUPS)
SCHEMES = ("ipp://", "ipps://", "usb://", "socket://", "dnssd://", "lpd://", "hp://", "hpfax://")
NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def parse_lpstat(text, dev_text=""):
    default = ""
    m = re.search(r"system default destination:\s*(\S+)", text)
    if m: default = m.group(1)
    uris = {}
    for line in dev_text.splitlines():
        mm = re.match(r"device for (\S+):\s*(.*)", line.strip())
        if mm: uris[mm.group(1)] = mm.group(2)
    out = []
    for line in text.splitlines():
        mm = re.match(r"printer (\S+) (is idle|now printing|disabled)(.*)", line)
        if mm:
            out.append({"name": mm.group(1), "state": mm.group(2).replace("is ", ""), "uri": uris.get(mm.group(1), ""), "default": mm.group(1) == default})
    return out


def pr_list():
    r = _run(["lpstat", "-p", "-d"], timeout=10, missing="CUPS tidak dipasang")
    v = _run(["lpstat", "-v"], timeout=10)
    return {"printers": parse_lpstat(r.stdout, v.stdout)}


def parse_lpinfo(text):
    out, seen = [], set()
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        cls, uri = parts
        if not uri.startswith(SCHEMES) or uri in ("socket", "lpd", "ipp", "ipps", "hp", "hpfax") or uri.rstrip("/") in ("socket:", "lpd:"):
            continue
        if uri.endswith("://") or uri in seen:
            continue
        seen.add(uri)
        label = re.sub(r"%20", " ", uri.split("/")[-1].split("?")[0]) or uri
        out.append({"uri": uri, "label": label, "kind": "usb" if uri.startswith("usb") else "rangkaian"})
    return out


def pr_discover():
    r = _run(["lpinfo", "-v"], timeout=40, missing="CUPS tidak dipasang")
    return {"devices": parse_lpinfo(r.stdout)}


def pr_add(name, uri):
    name, uri = str(name or ""), str(uri or "")
    if not NAME.match(name):
        raise FMError(400, "Nama printer hanya huruf, nombor, _ dan -")
    if not uri.startswith(SCHEMES) or re.search(r"\s|[;&|`$]", uri) or len(uri) > 300:
        raise FMError(400, "URI peranti tidak sah")
    r = _run(["lpadmin", "-p", name, "-E", "-v", uri, "-m", "everywhere"], timeout=90, missing="CUPS tidak dipasang")
    if r.returncode:
        raise FMError(502, "Gagal menambah printer (printer mungkin tidak menyokong cetakan tanpa pemacu): " + ((r.stderr or "").strip().splitlines() or [""])[-1][:140])
    return pr_list()


def pr_remove(name):
    if not NAME.match(str(name)):
        raise FMError(400, "Nama tidak sah")
    r = _run(["lpadmin", "-x", name], timeout=20, missing="CUPS tidak dipasang"); _chk(r)
    return pr_list()


def pr_default(name):
    if not NAME.match(str(name)):
        raise FMError(400, "Nama tidak sah")
    r = _run(["lpadmin", "-d", name], timeout=20, missing="CUPS tidak dipasang"); _chk(r)
    return pr_list()


def pr_test(name):
    if not NAME.match(str(name)):
        raise FMError(400, "Nama tidak sah")
    r = _run(["lp", "-d", name, "/usr/share/cups/data/testprint"], timeout=20, missing="CUPS tidak dipasang"); _chk(r)
    return {"ok": True}


# ------------------------------------------------------------ tetapan pantas (gaya Android/Windows)
def parse_wpctl(text):
    m = re.search(r"Volume:\s*([0-9.]+)", text)
    return {"volume": int(round(float(m.group(1)) * 100)) if m else None, "muted": "[MUTED]" in text}


def parse_brightness(text):
    parts = (text.strip().splitlines() or [""])[0].split(",")
    try:
        return int(parts[3].rstrip("%"))
    except (IndexError, ValueError):
        return None


def quick_status():
    out = {"wifi": None, "wwan": None, "bluetooth": None, "hotspot": None, "volume": None, "muted": False, "brightness": None, "battery": None}
    try: out.update(radio_status())
    except FMError: pass
    try: out["bluetooth"] = bt_status()["powered"]
    except FMError: out["bluetooth"] = None
    try: out["hotspot"] = hotspot_status()["active"]
    except FMError: pass
    try: out.update(parse_wpctl(_run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], timeout=4).stdout))
    except FMError: pass
    try: out["brightness"] = parse_brightness(_run(["brightnessctl", "-m"], timeout=4).stdout)
    except FMError: pass
    try:
        for p in __import__("pathlib").Path("/sys/class/power_supply").glob("BAT*"):
            out["battery"] = {"capacity": int((p / "capacity").read_text()), "status": (p / "status").read_text().strip()}
    except (OSError, ValueError): pass
    return out


def quick_set(b):
    k, v = b.get("key"), b.get("value")
    if k in ("wifi", "wwan"): radio_set(k, bool(v))
    elif k == "bluetooth": bt_power(bool(v))
    elif k == "volume":
        n = max(0, min(100, int(v))); _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{n}%"], timeout=4)
    elif k == "muted": _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if v else "0"], timeout=4)
    elif k == "brightness":
        n = max(5, min(100, int(v))); _run(["brightnessctl", "set", f"{n}%"], timeout=4, missing="brightnessctl tidak dipasang")
    else:
        raise FMError(400, "Kunci tidak sah")
    return quick_status()
