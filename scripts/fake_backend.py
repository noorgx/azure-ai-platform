"""OpenAI-compatible stand-in for load and failover tests: answers at once with fixed usage, so the
gateway's own cost shows. FAIL_RATE makes a share of calls answer 429 (a busy Azure OpenAI
deployment), to exercise the backend pool. Usage: uv run python scripts/fake_backend.py PORT [FAIL_RATE]"""

import json
import random
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8050
FAIL = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
COMPLETION = 50


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")
        if random.random() < FAIL:
            data = json.dumps({"error": {"code": "429", "message": "Rate limit"}}).encode()
            self.send_response(429)
        elif self.path.endswith("/embeddings"):
            inp = body.get("input", "")
            n = len(inp) if isinstance(inp, list) else 1
            data = json.dumps(
                {
                    "object": "list",
                    "data": [{"index": i, "embedding": [0.0] * 1024} for i in range(n)],
                    "usage": {"prompt_tokens": 8 * n, "total_tokens": 8 * n},
                }
            ).encode()
            self.send_response(200)
        else:
            prompt = sum(len(str(m.get("content", "")).split()) for m in body.get("messages", [])) + 10
            data = json.dumps(
                {
                    "id": "fake",
                    "object": "chat.completion",
                    "model": body.get("model"),
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": "ok " * COMPLETION},
                        }
                    ],
                    "usage": {
                        "prompt_tokens": prompt,
                        "completion_tokens": COMPLETION,
                        "total_tokens": prompt + COMPLETION,
                    },
                }
            ).encode()
            self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
