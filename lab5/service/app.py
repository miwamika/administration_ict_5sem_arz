from http.server import BaseHTTPRequestHandler, HTTPServer
import json

def body(path):
    if path == "/health":
        return 200, {"status": "ok"}
    if path == "/":
        return 200, {"service": "delivery"}
    return 404, {"error": "not found"}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, data = body(self.path)
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
