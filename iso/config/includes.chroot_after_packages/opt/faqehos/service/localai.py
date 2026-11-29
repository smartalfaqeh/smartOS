"""FaqehOS AI tempatan: Qwen2.5-Coder (GGUF) melalui llama.cpp `llama-server`.

Direka supaya sesuai dengan peranti:
- dimulakan hanya apabila diperlukan, dihentikan automatik selepas rehat (jimat RAM, CPU dan haba);
- dijalankan dengan keutamaan rendah (nice) dan bilangan thread separuh daripada teras CPU;
- semakan RAM sebelum dimulakan; jika tidak cukup, mesej jelas (bukan kerosakan).
Env untuk ujian: FAQEHOS_AI_DIR, FAQEHOS_LLAMA_SERVER.
"""
import os, json, time, threading, subprocess, urllib.request, urllib.error
from pathlib import Path
from fileops import FMError

PORT = int(os.environ.get("FAQEHOS_AI_PORT", 8099))
AI_DIR = Path(os.environ.get("FAQEHOS_AI_DIR", "/opt/faqehos/ai"))
HOME = Path.home()
IDLE_STOP = int(os.environ.get("FAQEHOS_AI_IDLE", 480))   # saat
_proc = None
_last = 0.0
_lock = threading.Lock()
_errlog = None


def init(home):
    global HOME
    HOME = Path(home)


def server_path():
    p = os.environ.get("FAQEHOS_LLAMA_SERVER")
    return Path(p) if p else AI_DIR / "llama" / "llama-server"


def models():
    out = []
    for d, bundled in ((AI_DIR / "models", True), (HOME / "Models", False)):
        if d.is_dir():
            for f in sorted(d.glob("*.gguf")):
                out.append({"name": f.name, "path": str(f), "size_mb": round(f.stat().st_size / 1048576), "bundled": bundled})
    return out


def pick_model(pref=None):
    ms = models()
    if pref:
        for m in ms:
            if m["name"] == pref:
                return m
    for m in ms:  # utamakan model Qwen yang disertakan
        if "qwen" in m["name"].lower() and m["bundled"]:
            return m
    return ms[0] if ms else None


def meminfo():
    d = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":")
        d[k] = int(v.split()[0]) // 1024
    return d.get("MemTotal", 0), d.get("MemAvailable", 0)


def recommend():
    total, avail = meminfo()
    cores = os.cpu_count() or 2
    if total < 3000:
        tier = "terlalu-kecil"; note = "RAM kurang daripada 3 GB: AI tempatan dinyahaktifkan secara lalai. Gunakan API awan."
    elif total < 6000:
        tier = "kecil"; note = "Sesuai: model 1.5B (kira-kira 1.5 GB RAM). Jawapan ringkas, semakan keselamatan asas dan pembetulan kod kecil."
    elif total < 12000:
        tier = "sederhana"; note = "Sesuai: model 1.5B dengan konteks lebih besar. Model 7B boleh diletakkan di ~/Models jika RAM bebas melebihi 8 GB."
    else:
        tier = "besar"; note = "RAM mencukupi untuk model 7B (letakkan fail .gguf dalam ~/Models) untuk kualiti kod yang lebih baik."
    return {"tier": tier, "note": note, "ram_total_mb": total, "ram_avail_mb": avail, "threads": max(2, cores // 2), "ctx": 4096 if total < 8000 else 8192}


def _healthy():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2) as r:
            return r.status == 200
    except (OSError, urllib.error.URLError):
        return False


def running():
    return _proc is not None and _proc.poll() is None and _healthy()


def status(pref=None):
    m = pick_model(pref)
    return {"installed": server_path().exists() and m is not None, "server": server_path().exists(), "model": m["name"] if m else None,
            "model_mb": m["size_mb"] if m else 0, "running": running(), "models": models(), "recommend": recommend(), "idle_stop_s": IDLE_STOP}


def start(pref=None):
    global _proc, _errlog
    with _lock:
        if running():
            return
        sp, m = server_path(), pick_model(pref)
        if not sp.exists():
            raise FMError(503, "Pelayan AI tempatan (llama.cpp) tidak dipasang dalam imej ini.")
        if not m:
            raise FMError(503, "Tiada model AI tempatan (.gguf) dijumpai. Letakkan model dalam ~/Models.")
        rec = recommend()
        need = int(m["size_mb"] * 1.35) + 300
        if rec["ram_avail_mb"] < need:
            raise FMError(503, f"RAM bebas tidak mencukupi untuk AI tempatan: {rec['ram_avail_mb']} MB bebas, kira-kira {need} MB diperlukan. Tutup aplikasi lain atau gunakan API awan.")
        if _proc and _proc.poll() is None:
            _proc.terminate()
        env = dict(os.environ, LD_LIBRARY_PATH=str(sp.parent))
        cmd = ["nice", "-n", "10", str(sp), "-m", m["path"], "--host", "127.0.0.1", "--port", str(PORT), "-c", str(rec["ctx"]), "-t", str(rec["threads"])]
        _errlog = open(HOME / "ai-local.log", "a")
        _errlog.write(f"\n== {time.strftime('%F %T')} {' '.join(cmd)}\n"); _errlog.flush()
        _proc = subprocess.Popen(cmd, stdout=_errlog, stderr=_errlog, env=env, start_new_session=True)
    for _ in range(240):  # maks ~2 minit (muat model)
        if _proc.poll() is not None:
            tail = ""
            try: tail = (HOME / "ai-local.log").read_text(errors="replace")[-300:]
            except OSError: pass
            raise FMError(502, "AI tempatan gagal dimulakan: " + tail.strip().splitlines()[-1][:200] if tail.strip() else "AI tempatan gagal dimulakan")
        if _healthy():
            return
        time.sleep(0.5)
    stop()
    raise FMError(504, "AI tempatan terlalu lama dimuatkan (peranti terlalu perlahan?).")


def stop():
    global _proc
    with _lock:
        if _proc and _proc.poll() is None:
            _proc.terminate()
            try: _proc.wait(8)
            except subprocess.TimeoutExpired: _proc.kill()
        _proc = None


def chat(messages, system, max_tokens=1024, temperature=0.2, pref=None):
    global _last
    start(pref)
    body = {"model": "qwen", "messages": ([{"role": "system", "content": system}] if system else []) + messages,
            "max_tokens": int(max_tokens), "temperature": temperature, "stream": False}
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            d = json.loads(r.read())
    except (OSError, urllib.error.URLError) as e:
        raise FMError(502, f"AI tempatan tidak menjawab: {e}")
    _last = time.time()
    try:
        return d["choices"][0]["message"]["content"]
    except (KeyError, IndexError):
        raise FMError(502, "Jawapan AI tempatan tidak sah")


def _reaper():
    while True:
        time.sleep(30)
        if _proc is not None and _proc.poll() is None and _last and time.time() - _last > IDLE_STOP:
            stop()


def start_reaper():
    threading.Thread(target=_reaper, daemon=True).start()
