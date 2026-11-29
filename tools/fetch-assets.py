#!/usr/bin/env python3
"""Muat turun aset besar semasa pembinaan (tidak disimpan dalam repositori):
  1. llama.cpp (llama-server, binari CPU rasmi ggml-org)             -> opt/faqehos/ai/llama
  2. Model Qwen2.5-Coder-1.5B-Instruct (GGUF Q4_K_M, Apache-2.0)      -> opt/faqehos/ai/models
  3. Enam aplikasi Craft (keluaran Linux x86_64 rasmi ArtCraft, MIT atau Apache-2.0) -> opt/faqehos/apps/<nama>
Penggunaan: python3 tools/fetch-assets.py [--only ai|apps|all] [--apps wordcraft,pdfcraft] [--no-model] [--dest PATH]
Kegagalan satu aset tidak menggagalkan keseluruhan (amaran sahaja) melainkan --strict.
"""
import argparse, os, re, shutil, sys, tarfile, tempfile, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEST = ROOT / "iso/config/includes.chroot_after_packages/opt/faqehos"
CRAFTS = ["pdfcraft", "wordcraft", "gridcraft", "photocraft", "soundcraft", "craft-anything"]
MODEL_URL = "https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
MODEL_FILE = "qwen2.5-coder-1.5b-instruct-q4_k_m.gguf"
UA = {"User-Agent": "FaqehOS-build"}


def log(*a):
    print("[fetch]", *a, flush=True)


def http_text(url, timeout=30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode().strip(), r.geturl()


def download(url, dest, min_bytes=1_000_000, tries=3):
    dest = Path(dest)
    for n in range(1, tries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            if dest.stat().st_size >= min_bytes:
                return dest
            raise IOError(f"saiz terlalu kecil ({dest.stat().st_size} bait)")
        except (urllib.error.URLError, OSError, IOError) as e:
            log(f"percubaan {n}/{tries} gagal: {url.split('/')[-1]}: {e}")
    raise RuntimeError("gagal memuat turun " + url)


def latest_tag(org, repo):
    """Tag keluaran stabil terkini melalui ubah hala /releases/latest (tanpa API, tiada had kadar)."""
    _, final = http_text(f"https://github.com/{org}/{repo}/releases/latest")
    m = re.search(r"/tag/([^/?#]+)$", final)
    if not m:
        raise RuntimeError(f"tiada tag keluaran untuk {org}/{repo}")
    return m.group(1)


def fetch_llama(dest):
    out = dest / "ai" / "llama"
    if (out / "llama-server").exists():
        log("llama.cpp sudah ada"); return
    tag, _ = http_text("https://github.com/ggml-org/llama.cpp/releases/download/v1.0.0/nightly-tag.txt")
    tag = tag.split()[0]
    url = f"https://github.com/ggml-org/llama.cpp/releases/download/{tag}/llama-{tag}-bin-ubuntu-x64.tar.gz"
    log("llama.cpp", tag)
    with tempfile.TemporaryDirectory() as td:
        tgz = download(url, Path(td) / "ll.tgz", 5_000_000)
        with tarfile.open(tgz) as t:
            t.extractall(td, filter="data") if sys.version_info >= (3, 12) else t.extractall(td)
        src = next(Path(td).glob("llama-*/llama-server")).parent
        out.mkdir(parents=True, exist_ok=True)
        for f in src.iterdir():  # hanya pelayan, pustaka ggml/llama dan lesen (buang alat yang tidak diperlukan)
            if f.name == "llama-server" or f.name.startswith(("lib", "LICENSE")):
                shutil.copy2(f, out / f.name, follow_symlinks=False)
    (out / "VERSION").write_text(tag + "\n")
    log("llama.cpp dipasang:", len(list(out.iterdir())), "fail")


def fetch_model(dest):
    out = dest / "ai" / "models"
    out.mkdir(parents=True, exist_ok=True)
    if (out / MODEL_FILE).exists() and (out / MODEL_FILE).stat().st_size > 900_000_000:
        log("model sudah ada"); return
    log("model Qwen2.5-Coder-1.5B (~1.1 GB)")
    download(MODEL_URL, out / MODEL_FILE, 900_000_000)
    (dest / "ai" / "LICENSE-Qwen2.5-Coder.txt").write_text(
        "Qwen2.5-Coder-1.5B-Instruct-GGUF (c) Alibaba Cloud / Qwen Team, lesen Apache-2.0.\n"
        "https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/blob/main/LICENSE\n"
        "llama.cpp (c) ggml-org, lesen MIT. https://github.com/ggml-org/llama.cpp\n")


def fetch_craft(dest, name):
    out = dest / "apps" / name
    tag = latest_tag("storytold", name)
    ver = tag.lstrip("v")
    if (out / "VERSION").exists() and (out / "VERSION").read_text().strip() == ver and (out / "bin" / name).exists():
        log(name, ver, "sudah ada"); return
    url = f"https://github.com/storytold/{name}/releases/download/{tag}/{name}-{ver}-linux-x86_64.tar.gz"
    log(name, ver)
    with tempfile.TemporaryDirectory() as td:
        tgz = download(url, Path(td) / "a.tgz", 20_000_000)
        with tarfile.open(tgz) as t:
            t.extractall(td, filter="data") if sys.version_info >= (3, 12) else t.extractall(td)
        src = next(Path(td).glob(f"{name}-*-linux-x86_64"))
        if out.exists():
            shutil.rmtree(out)
        (out / "bin").mkdir(parents=True)
        shutil.copy2(src / "bin" / name, out / "bin" / name)   # GUI sahaja (CLI dibuang untuk jimat ruang)
        os.chmod(out / "bin" / name, 0o755)
        if (src / "share").is_dir():
            shutil.copytree(src / "share", out / "share", symlinks=True)
    (out / "VERSION").write_text(ver + "\n")
    (out / "SOURCE").write_text(url + "\nLesen: MIT atau Apache-2.0 (pilihan anda); lihat share/doc\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="all", choices=["all", "ai", "apps"])
    ap.add_argument("--apps", default=",".join(CRAFTS)); ap.add_argument("--no-model", action="store_true")
    ap.add_argument("--dest", default=str(DEFAULT_DEST)); ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    dest = Path(a.dest)
    jobs = []
    if a.only in ("all", "ai"):
        jobs.append(("llama.cpp", lambda: fetch_llama(dest)))
        if not a.no_model:
            jobs.append(("model Qwen", lambda: fetch_model(dest)))
    if a.only in ("all", "apps"):
        for n in a.apps.split(","):
            if n in CRAFTS:
                jobs.append((n, lambda n=n: fetch_craft(dest, n)))
    bad = []
    for name, fn in jobs:
        try:
            fn()
        except Exception as e:
            log(f"AMARAN: {name} gagal: {e}"); bad.append(name)
    log("selesai;", "gagal: " + ", ".join(bad) if bad else "semua berjaya")
    sys.exit(1 if bad and a.strict else 0)


if __name__ == "__main__":
    main()
