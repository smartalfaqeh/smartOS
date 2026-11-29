"""Penjaga FaqehOS: semakan keselamatan menggunakan heuristik (deterministik) dan model AI tempatan (Qwen) sebagai pendapat kedua.

Prinsip: heuristik sentiasa berjalan; AI hanya menambah penilaian. Jika AI tiada, hasil tetap diberikan dengan ai=false.
Fail dan teks dihantar kepada AI TEMPATAN sahaja (tidak keluar daripada peranti) melainkan pengguna menyusun semula rantaian.
"""
import re, json
from pathlib import Path
from fileops import FMError

SCRIPT_PATTERNS = [
    (r"curl[^|\n]*\|\s*(ba|z)?sh", "memuat turun dan menjalankan skrip jauh"), (r"wget[^|\n]*\|\s*(ba|z)?sh", "memuat turun dan menjalankan skrip jauh"),
    (r"base64\s+(-d|--decode)", "menyahkod base64 (sering menyembunyikan kod)"), (r"/dev/tcp/", "sambungan rangkaian mentah (reverse shell)"),
    (r"\bnc\b[^\n]*\s-(e|c)\b", "netcat dengan shell"), (r"chmod\s+\+x\s+/tmp", "menjalankan fail daripada /tmp"),
    (r"crontab\b|systemctl\s+enable", "kegigihan (cron/systemd)"), (r"\.ssh/(authorized_keys|id_)", "akses kunci SSH"),
    (r"xmrig|stratum\+tcp|cryptonight|coinhive", "perlombongan kripto"), (r"rm\s+-rf\s+(/|~|\$HOME)(\s|$)", "pemadaman besar-besaran"),
    (r"\beval\s*\(|\bexec\s*\(|os\.system|subprocess\.", "pelaksanaan kod dinamik"), (r"LD_PRELOAD|ptrace\(", "suntikan proses"),
    (r"keylog|GetAsyncKeyState|xinput\s+test", "perakam kekunci"), (r"document\.cookie|localStorage\.getItem\([^)]*token", "mencuri kuki/token"),
]
SPAM_PATTERNS = [
    (r"bit\.ly|tinyurl|t\.co/|goo\.gl|is\.gd|cutt\.ly|rb\.gy", "pautan dipendekkan"), (r"tahniah[^.\n]{0,40}(menang|terpilih)|you('| ha)ve won|winner", "dakwaan menang hadiah"),
    (r"\botp\b|kod\s*tac|tac\s*code|kata\s*laluan\s*anda|verify your account|sahkan akaun", "meminta kod/kata laluan"),
    (r"segera|urgent|dalam\s*\d+\s*jam|akaun\s*(anda\s*)?(akan\s*)?(disekat|digantung|ditutup)", "desakan masa/ugutan"),
    (r"pinjaman\s*(segera|mudah)|loan\s*approved|crypto\s*giveaway|pelaburan\s*(untung|pasti)", "tawaran kewangan mencurigakan"),
    (r"klik\s*(di\s*)?sini|click\s*here|login\s*now|log\s*masuk\s*sekarang", "umpan klik"),
    (r"(maybank|cimb|bank\s*islam|rhb|public\s*bank|paypal|touch\s*n\s*go|tng|lhdn|pdrm|jpj)[^\n]{0,60}(http|\.com|\.xyz|\.top)", "meniru institusi"),
]


def find(patterns, text):
    seen, out = set(), []
    for pat, msg in patterns:
        if re.search(pat, text, re.I) and msg not in seen:
            seen.add(msg); out.append(msg)
    return out


def parse_json(s):
    if not s:
        return None
    m = re.search(r"\{.*\}", s, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def _level(findings, verdict=None):
    if verdict in ("malicious", "berbahaya", "spam", "phishing", "scam"):
        return "tinggi"
    if verdict in ("suspicious", "mencurigakan") or len(findings) >= 3:
        return "tinggi" if len(findings) >= 3 else "sederhana"
    return "sederhana" if findings else "rendah"


SYS_APP = ("Anda pakar keselamatan. Semak kod HTML/JavaScript berikut dari aplikasi web kecil. Cari: pencurian data atau kuki, penghantaran data ke pelayan luar, "
           "perlombongan kripto, perakam kekunci, phishing, kod yang dikaburkan dengan sengaja, atau tingkah laku yang tidak sepadan dengan tujuan aplikasi. "
           'Jawab HANYA dengan JSON: {"verdict":"safe"|"suspicious"|"malicious","reasons":["...","..."]}. Alasan dalam Bahasa Melayu, ringkas.')
SYS_TEXT = ("Anda penapis spam dan penipuan. Klasifikasikan mesej berikut. "
            'Jawab HANYA dengan JSON: {"label":"ok"|"spam"|"phishing"|"scam","confidence":0.0-1.0,"reason":"..."}. Alasan dalam Bahasa Melayu, ringkas.')
SYS_FILE = ("Anda penganalisis perisian hasad. Nilai skrip/fail teks berikut: adakah ia berniat jahat (backdoor, pencuri maklumat, perlombongan, ransomware, kegigihan)? "
            'Jawab HANYA dengan JSON: {"verdict":"safe"|"suspicious"|"malicious","reasons":["..."]}. Alasan dalam Bahasa Melayu, ringkas.')


def review_app(html, ask):
    """ask(system, user) -> teks AI atau melemparkan ralat. Pulangan: dict."""
    from_h = find(SCRIPT_PATTERNS, html)
    ai = None
    try:
        ai = parse_json(ask(SYS_APP, "Kod aplikasi:\n" + html[:12000]))
    except Exception:
        ai = None
    verdict = (ai or {}).get("verdict")
    return {"level": _level(from_h, verdict), "heuristics": from_h, "ai_used": ai is not None, "verdict": verdict,
            "reasons": [str(x)[:200] for x in (ai or {}).get("reasons", [])][:6]}


def classify_text(text, ask):
    text = str(text or "")[:4000]
    if len(text.strip()) < 3:
        raise FMError(400, "Teks terlalu pendek")
    hs = find(SPAM_PATTERNS, text)
    ai = None
    try:
        ai = parse_json(ask(SYS_TEXT, "Mesej:\n" + text))
    except Exception:
        ai = None
    label = (ai or {}).get("label") if (ai or {}).get("label") in ("ok", "spam", "phishing", "scam") else None
    if label is None:
        label = "spam" if len(hs) >= 2 else ("mencurigakan" if hs else "ok")
    elif label == "ok" and len(hs) >= 3:
        label = "mencurigakan"
    return {"label": label, "heuristics": hs, "ai_used": ai is not None, "confidence": (ai or {}).get("confidence"), "reason": str((ai or {}).get("reason", ""))[:300]}


def analyze_file(path, ask, safe):
    p = safe(path)
    if not p.is_file():
        raise FMError(400, "Bukan fail")
    size = p.stat().st_size
    if size > 400_000:
        raise FMError(413, "Fail terlalu besar untuk semakan teks (maks 400 KB). Gunakan imbasan ClamAV untuk fail besar.")
    raw = p.read_bytes()
    if b"\x00" in raw[:2048]:
        return {"level": "tidak-pasti", "heuristics": [], "ai_used": False, "verdict": None, "reasons": ["Fail binari: gunakan imbasan ClamAV."], "kind": "binari"}
    text = raw.decode("utf-8", "replace")
    hs = find(SCRIPT_PATTERNS, text)
    ai = None
    try:
        ai = parse_json(ask(SYS_FILE, "Isi fail (" + p.name + "):\n" + text[:10000]))
    except Exception:
        ai = None
    verdict = (ai or {}).get("verdict")
    return {"level": _level(hs, verdict), "heuristics": hs, "ai_used": ai is not None, "verdict": verdict,
            "reasons": [str(x)[:200] for x in (ai or {}).get("reasons", [])][:6], "kind": "teks"}
