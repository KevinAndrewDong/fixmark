import tempfile
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fixmark.errors import FixmarkError
from fixmark.model import ChatClient, ModelConfig, load_config
from tests.support import completion, model_server


class ModelTests(unittest.TestCase):
    def test_http_transport_and_reported_usage(self):
        with model_server(lambda body: completion({"hello": "world"})) as (url, requests):
            client = ChatClient(ModelConfig(url, "test-model", "do-not-print"))
            result = client.complete([{"role": "user", "content": "Return JSON"}])
        self.assertEqual(result["content"], {"hello": "world"})
        self.assertEqual(result["usage"], {"input_tokens": 10, "output_tokens": 5})
        self.assertEqual(requests[0]["path"], "/v1/chat/completions")
        self.assertEqual(requests[0]["headers"]["Authorization"], "Bearer do-not-print")
        self.assertEqual(requests[0]["body"]["model"], "test-model")
        self.assertGreaterEqual(result["elapsed_seconds"], 0)
        self.assertNotIn("do-not-print", repr(client.config))

    def test_missing_usage_is_unknown(self):
        with model_server(lambda body: completion({"ok": True}, usage=False)) as (url, _):
            result = ChatClient(ModelConfig(url, "test", "")).complete([])
        self.assertEqual(result["usage"], {"input_tokens": None, "output_tokens": None})

    def test_http_error_never_echoes_body_or_key(self):
        with model_server(lambda body: (401, b"secret error do-not-print")) as (url, _):
            with self.assertRaises(FixmarkError) as caught:
                ChatClient(ModelConfig(url, "test", "do-not-print")).complete([])
        self.assertIn("401", str(caught.exception))
        self.assertNotIn("do-not-print", str(caught.exception))
        self.assertTrue(caught.exception.__context__.closed)

    def test_bad_json_and_oversized_response_are_errors(self):
        for payload in [b"not json", b"x" * (2 * 1024 * 1024 + 1)]:
            with self.subTest(size=len(payload)), model_server(lambda body: (200, payload)) as (url, _):
                with self.assertRaises(FixmarkError):
                    ChatClient(ModelConfig(url, "test", "")).complete([])

    def test_env_file_does_not_execute_shell_expansion(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "models.env"
            marker = Path(temp) / "executed"
            path.write_text("MODEL_BASE_URL='http://127.0.0.1:1234/v1'\n"
                            "MODEL_NAME='test model'\n"
                            "MODEL_API_KEY='$(touch " + str(marker) + ")'\n")
            config = load_config(path, environ={})
            self.assertEqual(config.model, "test model")
            self.assertIn("$(touch", config.api_key)
            self.assertFalse(marker.exists())

    def test_process_environment_overrides_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "models.env"
            path.write_text("MODEL_NAME=file-model\nMODEL_BASE_URL=https://example.invalid/v1\n")
            self.assertEqual(load_config(path, environ={"MODEL_NAME": "env-model"}).model, "env-model")

    def test_missing_configuration_is_actionable(self):
        with self.assertRaises(FixmarkError) as caught:
            load_config(environ={})
        self.assertIn("MODEL_NAME", str(caught.exception))

    def test_malformed_base_urls_are_clean_configuration_errors(self):
        for url in ("http://[::1", "http://127.0.0.1:bad/v1", "http://localhost:70000/v1", "http://localhost/\nsecret"):
            with self.subTest(url=url), self.assertRaises(FixmarkError):
                ModelConfig(url, "test")

    def test_malformed_completion_choices_are_clean_errors(self):
        for choice in (None, [], "invalid", {"message": []}):
            with self.subTest(choice=choice), model_server(lambda body: (200, {"choices": [choice]})) as (url, _):
                with self.assertRaises(FixmarkError):
                    ChatClient(ModelConfig(url, "test")).complete([])

    def test_total_deadline_stops_dripping_headers_and_body(self):
        for phase in ('headers', 'body'):
            with self.subTest(phase=phase):
                class Handler(BaseHTTPRequestHandler):
                    drip_phase = phase

                    def log_message(self, *args):
                        pass

                    def do_POST(self):
                        self.rfile.read(int(self.headers['Content-Length']))
                        raw = json.dumps(completion({'ok': True})[1]).encode()
                        headers = ('HTTP/1.1 200 OK\r\nContent-Length: ' + str(len(raw)) + '\r\n\r\n').encode()
                        try:
                            if self.drip_phase == 'body':
                                self.wfile.write(headers)
                            for chunk in (headers if self.drip_phase == 'headers' else raw):
                                self.wfile.write(bytes([chunk]))
                                self.wfile.flush()
                                time.sleep(0.02)
                            if self.drip_phase == 'headers':
                                self.wfile.write(raw)
                        except OSError:
                            pass

                server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
                thread = threading.Thread(target=server.serve_forever,
                                          kwargs={'poll_interval': 0.01}, daemon=True)
                thread.start()
                try:
                    started = time.monotonic()
                    with self.assertRaises(FixmarkError):
                        ChatClient(ModelConfig(f'http://127.0.0.1:{server.server_port}',
                                               'test', timeout=0.15)).complete([])
                    self.assertLess(time.monotonic() - started, 0.6)
                    # Some environments proxy loopback TCP, so server-side EOF
                    # can lag behind client shutdown. The client must release
                    # its blocked network worker, not merely stop waiting.
                    workers = [t for t in threading.enumerate() if t.name == 'fixmark-http']
                    for worker in workers:
                        worker.join(timeout=0.5)
                        self.assertFalse(worker.is_alive(), 'Expired HTTP worker remained blocked')
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join()
