"""Serve interview_practice.html on a separate port from the Flask API."""

import http.server
import os
import socketserver

PORT = 5500
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def end_headers(self):
        if self.path.endswith((".html", ".js")):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()


if __name__ == "__main__":
    os.chdir(BASE_DIR)
    socketserver.TCPServer.allow_reuse_address = True
    try:
        httpd = socketserver.TCPServer(("", PORT), Handler)
    except OSError as e:
        if e.errno == 48:
            print(f"Port {PORT} is already in use.")
            print(f"Stop the old server:  lsof -ti :{PORT} | xargs kill")
            print(f"Or open the app at:  http://localhost:{PORT}/interview_practice.html")
        raise SystemExit(1) from e
    print(f"Frontend: http://localhost:{PORT}/interview_practice.html")
    print("Backend API should be running separately on http://localhost:8001")
    httpd.serve_forever()
