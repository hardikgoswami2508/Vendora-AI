import base64
import json
import os
import socket
import threading
import time
import traceback
import urllib.error
import urllib.request

BASE = os.environ.get("BASE", "http://localhost:8000")
WEB = os.environ.get("WEB", "http://localhost:3000")
RESULTS = []
TOKENS = {}
PW = {"admin": ("admin@vendora.ai", "admin123"), "recruiter": ("recruiter@vendora.ai", "demo123"),
      "hr": ("hr@vendora.ai", "demo123"), "hm": ("manager@vendora.ai", "demo123"),
      "vendor": ("vendor@nexustech.io", "demo123"), "mgmt": ("leadership@vendora.ai", "demo123"),
      "emp": ("consultant@vendora.ai", "demo123")}


def api(method, path, body=None, token=None, raw=False, base=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request((base or BASE) + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + TOKENS.get(token, token))
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            b, st, hd = r.read(), r.status, dict(r.headers)
    except urllib.error.HTTPError as e:
        b, st, hd = e.read(), e.code, dict(e.headers)
    if raw:
        return st, b, hd
    try:
        j = json.loads(b) if b else None
    except ValueError:
        j = b
    return st, j


def login(role):
    email, pw = PW[role]
    st, j = api("POST", "/api/auth/login", {"email": email, "password": pw})
    if st == 200:
        TOKENS[role] = j["token"]
    return st, j


def check(fid, module, feature, cond, detail=""):
    RESULTS.append({"id": fid, "module": module, "feature": feature, "pass": bool(cond), "detail": str(detail)[:600]})
    if not cond:
        print(f"  FAIL {fid} [{module}] {feature} :: {str(detail)[:400]}", flush=True)
    return bool(cond)


def section(name):
    def deco(fn):
        def run():
            print(f"== {name}", flush=True)
            try:
                fn()
            except Exception as e:
                check(f"EXC-{fn.__name__}", name, f"Section crashed: {fn.__name__}", False, traceback.format_exc()[-800:])
        run.__name__ = fn.__name__
        return run
    return deco


def b64file(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


def outbox(q=None):
    st, j = api("GET", "/api/outbox" + (f"?q={urllib.request.quote(q)}" if q else ""), token="admin")
    return j.get("emails", []) if st == 200 else []


def save(path):
    with open(path, "w") as f:
        json.dump(RESULTS, f, indent=1)
    p = sum(1 for r in RESULTS if r["pass"])
    print(f"\nTOTAL {len(RESULTS)}  PASS {p}  FAIL {len(RESULTS) - p}")


# ── minimal SMTP sink for delivery tests ──
class SmtpSink:
    def __init__(self, port=2525):
        self.port, self.messages = port, []
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.sock.listen(5)
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            c, _ = self.sock.accept()
            threading.Thread(target=self.handle, args=(c,), daemon=True).start()

    def handle(self, c):
        f = c.makefile("rb")
        send = lambda s: c.sendall((s + "\r\n").encode())
        send("220 sink ready")
        msg = {"rcpt": [], "data": b""}
        try:
            while True:
                line = f.readline()
                if not line:
                    break
                cmd = line.decode(errors="replace").strip()
                up = cmd.upper()
                if up.startswith("EHLO") or up.startswith("HELO"):
                    c.sendall(b"250-sink\r\n250 AUTH PLAIN LOGIN\r\n")
                elif up.startswith("AUTH"):
                    send("235 ok")
                elif up.startswith("MAIL FROM"):
                    msg["from"] = cmd
                    send("250 ok")
                elif up.startswith("RCPT TO"):
                    msg["rcpt"].append(cmd)
                    send("250 ok")
                elif up == "DATA":
                    send("354 go")
                    data = b""
                    while True:
                        l2 = f.readline()
                        if l2 in (b".\r\n", b".\n", b""):
                            break
                        data += l2
                    msg["data"] = data
                    self.messages.append(dict(msg))
                    msg = {"rcpt": [], "data": b""}
                    send("250 queued")
                elif up == "QUIT":
                    send("221 bye")
                    break
                else:
                    send("250 ok")
        finally:
            c.close()
