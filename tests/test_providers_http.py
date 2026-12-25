"""Uji jalur HTTP sungguhan (urllib) terhadap server palsu lokal; tanpa jaringan eksternal."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from mcg.llm import LLMError
from mcg.providers import PROVIDERS, HTTPModel

RESPONSES = {
    "/v1/chat/completions": {"choices": [{"message": {"content": "dari gpt"}, "finish_reason": "stop"}]},
    "/chat/completions": {"choices": [{"message": {"content": "dari deepseek"}, "finish_reason": "stop"}]},
    "/v1beta/models/gemini-2.5-pro:generateContent": {"candidates": [{"content": {"parts": [{"text": "dari gemini"}]}, "finishReason": "STOP"}]},
}


class Handler(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.received.append((self.path, dict(self.headers), body))
        payload = RESPONSES.get(self.path)
        self.send_response(200 if payload else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload or {"error": "tidak ada"}).encode())

    def log_message(self, *args):
        pass


@pytest.fixture()
def server():
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    Handler.received.clear()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


@pytest.mark.parametrize("name,base,expected", [("gpt", "/v1", "dari gpt"), ("deepseek", "", "dari deepseek"), ("gemini", "", "dari gemini")])
def test_real_http_roundtrip(server, name, base, expected):
    llm = HTTPModel(PROVIDERS[name], api_key="k-lokal", base_url=server + base)
    assert llm.complete("uji", "sistem", "halo") == expected
    path, headers, body = Handler.received[0]
    lowered = {k.lower(): v for k, v in headers.items()}  # nama header tidak peka huruf besar-kecil
    assert lowered.get("authorization") == "Bearer k-lokal" or lowered.get("x-goog-api-key") == "k-lokal"
    assert "halo" in json.dumps(body)


def test_http_404_becomes_llm_error(server):
    llm = HTTPModel(PROVIDERS["gpt"], api_key="k", base_url=server + "/salah")
    with pytest.raises(LLMError, match="404"):
        llm.complete("uji", "s", "p")
