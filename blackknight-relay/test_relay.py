import contextlib
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import arena
import router


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.reply({"data": [{"id": self.server.name}]})

    def reply(self, value):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(value).encode())

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/apply-template":
            return self.reply({"prompt": json.dumps(data)})
        if self.path == "/tokenize":
            return self.reply({"tokens": [0] * len(data["content"])})
        self.server.calls.append(data)
        self.reply({"choices": [{"message": {"content": "short result"}}]})


class RelayTest(unittest.TestCase):
    def serve(self, handler, name):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        server.calls, server.name = [], name
        threading.Thread(target=server.serve_forever, daemon=True,
                         kwargs={"poll_interval": 0.01}).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.url = f"http://127.0.0.1:{server.server_port}"
        return server

    def setUp(self):
        self.a = self.serve(Fake, "first")
        self.b = self.serve(Fake, "second")
        self.relay = self.serve(router.Handler, "relay")
        self.relay.slot = threading.Lock()
        self.relay.output_tokens = 128
        self.relay.routes = {}
        for alias, server, context in [(router.MODEL, self.a, 4096), ("peer", self.b, 1600)]:
            backend = router.Backend(server.url, context, 3)
            self.relay.routes[alias] = backend, router.chunk_graph(backend)

    def call(self, path, body=None):
        data = json.dumps(body).encode() if body else None
        with urlopen(Request(self.relay.url + "/v1" + path, data=data), timeout=5) as r:
            return json.load(r)

    def test_blind(self):
        output = io.StringIO()

        def vote(_):
            self.assertNotIn("peer", output.getvalue())
            return "A"

        with contextlib.redirect_stdout(output):
            winner = arena.compare(self.call, [router.MODEL, "peer"], "review", vote)
        self.assertIn("A = " + winner, output.getvalue())
        for server in [self.a, self.b]:
            self.assertEqual(len(server.calls), 1)
            self.assertEqual(server.calls[0]["model"], server.name)
            self.assertNotIn("tools", server.calls[0])

    def test_unknown(self):
        with self.assertRaises(HTTPError) as error:
            self.call("/chat/completions", {"model": "typo", "messages": []})
        self.assertEqual(error.exception.code, 400)
        self.assertFalse(self.a.calls or self.b.calls)

    def test_default(self):
        self.call("/chat/completions", {"messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(len(self.a.calls), 1)
        self.assertFalse(self.b.calls)

    def test_protected(self):
        messages = [{"role": "system", "content": "keep"},
                    {"role": "developer", "content": "rules"},
                    {"role": "user", "content": "debug"},
                    {"role": "assistant", "tool_calls": [{"id": "t", "type": "function",
                     "function": {"name": "read", "arguments": "{}"}}]},
                    {"role": "tool", "tool_call_id": "t", "content": "z" * 2100}]
        self.call("/chat/completions", {"model": "peer", "messages": messages})
        result = self.b.calls[-1]["messages"]
        self.assertEqual(result[:-1], messages[:-1])
        self.assertEqual(result[-1], dict(messages[-1], content="short result"))
        self.assertGreater(len(self.b.calls), 1)

    def test_overflow(self):
        with self.assertRaises(HTTPError) as error:
            self.call("/chat/completions", {"model": "peer", "messages": [
                {"role": "user", "content": "x" * 1900}]})
        self.assertEqual(error.exception.code, 400)
        self.assertFalse(self.b.calls)
