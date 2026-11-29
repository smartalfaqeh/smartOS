#!/usr/bin/env python3
"""Pelayan llama.cpp palsu untuk ujian: meniru /health dan /v1/chat/completions."""
import argparse, json
from http.server import BaseHTTPRequestHandler, HTTPServer
ap = argparse.ArgumentParser(); ap.add_argument("-m"); ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8099)
ap.add_argument("-c"); ap.add_argument("-t"); a, _ = ap.parse_known_args()
class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def _j(self, o, c=200):
        d = json.dumps(o).encode(); self.send_response(c); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
    def do_GET(self):
        self._j({"status": "ok"}) if self.path == "/health" else self._j({}, 404)
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); b = json.loads(self.rfile.read(n) or b"{}")
        msgs = b.get("messages", []); sysm = msgs[0]["content"] if msgs and msgs[0]["role"] == "system" else ""; user = msgs[-1]["content"] if msgs else ""
        if "penapis spam" in sysm:
            out = json.dumps({"label": "phishing" if "otp" in user.lower() else "ok", "confidence": 0.93, "reason": "ujian"})
        elif "pakar keselamatan" in sysm:
            out = json.dumps({"verdict": "suspicious" if "eval(" in user else "safe", "reasons": ["ujian: menggunakan eval"] if "eval(" in user else []})
        elif "penganalisis perisian hasad" in sysm:
            out = json.dumps({"verdict": "malicious" if "curl" in user else "safe", "reasons": ["ujian: skrip jauh"] if "curl" in user else []})
        else:
            out = "OK dari Qwen palsu"
        self._j({"choices": [{"message": {"role": "assistant", "content": out}}]})
HTTPServer((a.host, a.port), H).serve_forever()
