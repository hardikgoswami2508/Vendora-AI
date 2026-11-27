#!/usr/bin/env python3
"""
Vendora AI — Full Stack Launcher
Runs the API (port 8000) and the frontend (port 3000) in one process.
Stop everything with Ctrl+C.
"""
import http.server
import importlib.util
import mimetypes
import os
import socketserver
import sys
import threading
import time
import webbrowser

mimetypes.add_type("application/javascript", ".js")  # Windows registries sometimes map .js to text/plain

ROOT = os.path.dirname(os.path.abspath(__file__))

for _stream in (sys.stdout, sys.stderr):  # never crash on consoles that cannot print emoji
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass
CLIENT_DIR = os.path.join(ROOT, "client")
API_PORT = int(os.environ.get("VENDORA_API_PORT", "8000"))
WEB_PORT = int(os.environ.get("VENDORA_WEB_PORT", "3000"))


def load_backend():
    spec = importlib.util.spec_from_file_location("vendora_server", os.path.join(ROOT, "server", "index.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=CLIENT_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args):
        pass


class WebServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    # On Windows, address reuse lets two copies share a port silently; bind exclusively there instead
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

    def server_bind(self):
        import socket
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    print("=" * 50)
    print("  🚀 Vendora AI — Starting Full Stack")
    print("=" * 50)

    backend = load_backend()
    print(f"  Version {backend.APP_VERSION}  ({backend.APP_BUILD})")
    other = backend.running_instance(API_PORT)
    if other:
        sys.exit(f"\n❌ Another copy of Vendora AI (version {other.get('version', 'older than 1.4')}) is still running "
                 f"on port {API_PORT}.\n   Close the old window/terminal, or end the 'python' process in Task Manager, "
                 f"then run start.py again.")
    try:
        backend.init_db()
        api = backend.VendoraServer(("0.0.0.0", API_PORT), backend.VendoraHandler)
    except OSError as e:
        sys.exit(f"❌ Could not start the API on port {API_PORT}: {e}\n"
                 f"   Another copy may already be running. Stop it, or set VENDORA_API_PORT.")
    try:
        web = WebServer(("", WEB_PORT), QuietHandler)
    except OSError as e:
        api.server_close()
        sys.exit(f"❌ Could not start the frontend on port {WEB_PORT}: {e}\n"
                 f"   Stop the other process, or set VENDORA_WEB_PORT.")

    threading.Thread(target=api.serve_forever, daemon=True).start()
    threading.Thread(target=web.serve_forever, daemon=True).start()

    print(f"\n✅ Both servers running! (Vendora AI {backend.APP_VERSION})")
    print(f"   Frontend → http://localhost:{WEB_PORT}")
    print(f"   Backend  → http://localhost:{API_PORT}  (also serves the app)")
    print(f"   Login    → admin@vendora.ai / admin123")
    print(f"   Demo     → recruiter@, hr@, manager@, leadership@, consultant@vendora.ai and vendor@nexustech.io (password demo123)")
    print(f"   Careers  → http://localhost:{WEB_PORT}/careers.html")
    print("\n   Press Ctrl+C to stop\n")

    if os.environ.get("VENDORA_NO_BROWSER") != "1":
        try:
            webbrowser.open(f"http://localhost:{WEB_PORT}")
        except Exception:
            pass

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Shutting down Vendora AI")
    finally:
        web.shutdown()
        api.shutdown()
        web.server_close()
        api.server_close()


if __name__ == "__main__":
    main()
