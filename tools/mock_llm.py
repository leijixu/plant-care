"""OpenAI-compatible mock for verifying the RAG generation path without a key."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        context = payload["messages"][-1]["content"]
        answer = "模拟模型回答：根据知识条目 [1]，先剪除病叶并减少浇水。"
        body = json.dumps(
            {"choices": [{"message": {"content": answer}}]},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        print(f"mock llm hit, context chars={len(context)}")

    def log_message(self, format: str, *args) -> None:
        return None


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8010), Handler).serve_forever()
