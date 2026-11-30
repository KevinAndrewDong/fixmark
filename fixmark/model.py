"""Small Chat Completions adapter; secrets never enter reports or errors."""

import json
import http.client
import os
import queue
import re
import shlex
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from .errors import FixmarkError

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_REQUEST_BYTES = 512 * 1024


@dataclass(frozen=True)
class ModelConfig:
    base_url: str
    model: str
    api_key: str = field(default="", repr=False)
    timeout: float = 60

    def __post_init__(self):
        try:
            if not isinstance(self.base_url, str) or any(ord(c) <= 32 or ord(c) == 127 for c in self.base_url):
                raise ValueError("Invalid URL characters")
            parsed = urllib.parse.urlsplit(self.base_url)
            # Accessing .port validates non-numeric and out-of-range ports.
            port = parsed.port
        except ValueError:
            raise FixmarkError("MODEL_BASE_URL must be a valid HTTP(S) base URL with a valid port.") from None
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise FixmarkError("MODEL_BASE_URL must be an HTTP(S) base URL without credentials or query parameters.")
        if not isinstance(self.model, str) or not self.model.strip():
            raise FixmarkError("MODEL_NAME must be set.")
        if not 0 < self.timeout <= 300:
            raise FixmarkError("Model timeout must be greater than 0 and at most 300 seconds.")


def load_config(env_file=None, environ=None):
    values = {}
    if env_file:
        try:
            content = Path(env_file).expanduser().read_text()
        except (OSError, UnicodeError) as exc:
            raise FixmarkError("Could not read the specified env file.") from exc
        for number, raw in enumerate(content.splitlines(), 1):
            line = raw.strip().removeprefix("export ")
            if not line or line.startswith("#"):
                continue
            key, sep, value = line.partition("=")
            if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key.strip()):
                raise FixmarkError(f"Invalid env file entry at line {number}.")
            try:
                parts = shlex.split(value, comments=True, posix=True)
            except ValueError as exc:
                raise FixmarkError(f"Invalid env file quoting at line {number}.") from exc
            if len(parts) > 1:
                raise FixmarkError(f"Quote values containing spaces at env file line {number}.")
            values[key.strip()] = parts[0] if parts else ""
    values.update(os.environ if environ is None else environ)

    def setting(*keys, default=""):
        return next((values[key] for key in keys if values.get(key)), default)

    model = setting("FIXMARK_MODEL", "MODEL_NAME", "OPENAI_MODEL")
    if not model:
        raise FixmarkError("Set MODEL_NAME and MODEL_BASE_URL, or pass --env-file with those settings.")
    return ModelConfig(
        setting("FIXMARK_BASE_URL", "MODEL_BASE_URL", "OPENAI_BASE_URL", default="https://api.openai.com/v1"),
        model,
        setting("FIXMARK_API_KEY", "MODEL_API_KEY", "OPENAI_API_KEY"),
    )


def parse_object(text):
    if not isinstance(text, str):
        raise FixmarkError("Model response content must be a JSON string.")
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        value = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise FixmarkError("Model did not return a valid JSON object.") from exc
    if not isinstance(value, dict):
        raise FixmarkError("Model response must be a JSON object.")
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # A redirect must not forward Authorization to a different endpoint.
        return None


class _Transport:
    """Keep sockets cancellable while the caller enforces a total deadline."""

    def __init__(self):
        self.lock = threading.Lock()
        self.sockets = set()
        self.cancelled = False

    def track(self, sock):
        with self.lock:
            if not self.cancelled:
                self.sockets.add(sock)
                return
        sock.close()
        raise TimeoutError('Model request deadline expired')

    def connect(self, *args, **kwargs):
        sock = socket.create_connection(*args, **kwargs)
        self.track(sock)
        return sock

    def close(self):
        with self.lock:
            self.cancelled = True
            sockets, self.sockets = self.sockets, set()
        for sock in sockets:
            try:
                # Closing a buffered reader from another thread may block on
                # its lock. Shutting down the socket wakes the reader first.
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()


class _TrackedConnection:
    def __init__(self, transport, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.transport = transport
        # HTTPConnection uses this hook before proxy CONNECT or TLS setup.
        self._create_connection = transport.connect

    def connect(self):
        super().connect()
        # TLS wraps/detaches the original socket; retain its replacement too.
        self.transport.track(self.sock)


class _HTTPConnection(_TrackedConnection, http.client.HTTPConnection):
    pass


class _HTTPSConnection(_TrackedConnection, http.client.HTTPSConnection):
    pass


class _HTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, transport):
        super().__init__()
        self.transport = transport

    def http_open(self, request):
        return self.do_open(partial(_HTTPConnection, self.transport), request)


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, transport):
        super().__init__()
        self.transport = transport

    def https_open(self, request):
        return self.do_open(partial(_HTTPSConnection, self.transport), request, context=self._context)


def _request(request, timeout):
    # Socket timeouts bound inactivity, so a dribbling peer can evade them.
    # A daemon worker also bounds the caller when OS DNS cannot be cancelled.
    deadline = time.monotonic() + timeout
    transport, result = _Transport(), queue.Queue(maxsize=1)

    def receive():
        try:
            opener = urllib.request.build_opener(_NoRedirect(), _HTTPHandler(transport), _HTTPSHandler(transport))
            with opener.open(request, timeout=timeout) as response:
                result.put((True, response.read(MAX_RESPONSE_BYTES + 1)))
        except Exception as exc:
            result.put((False, exc))
        finally:
            transport.close()

    threading.Thread(target=receive, name='fixmark-http', daemon=True).start()
    try:
        try:
            succeeded, value = result.get(timeout=max(0, deadline - time.monotonic()))
        except queue.Empty:
            raise TimeoutError('Model request deadline expired') from None
        if not succeeded:
            raise value
        return value
    finally:
        transport.close()


class ChatClient:
    def __init__(self, config):
        self.config = config

    def complete(self, messages):
        payload = json.dumps({"model": self.config.model, "messages": messages,
                              "stream": False}, ensure_ascii=True).encode()
        if len(payload) > MAX_REQUEST_BYTES:
            raise FixmarkError("Model request exceeds 512 KiB; reduce context or tool rounds.")
        endpoint = self.config.base_url.rstrip("/")
        if not endpoint.endswith("/chat/completions"):
            endpoint += "/chat/completions"
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = "Bearer " + self.config.api_key
        request = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
        start = time.perf_counter()
        try:
            raw = _request(request, self.config.timeout)
        except urllib.error.HTTPError as exc:
            exc.close()
            raise FixmarkError(f"Model endpoint returned HTTP {exc.code}; check provider configuration.") from None
        except (OSError, urllib.error.URLError, http.client.HTTPException, ValueError) as exc:
            raise FixmarkError("Could not reach the model endpoint; check the endpoint and timeout.") from None
        if len(raw) > MAX_RESPONSE_BYTES:
            raise FixmarkError("Model response exceeds 2 MiB.")
        try:
            body = json.loads(raw)
            if not isinstance(body, dict) or not isinstance(body.get("choices"), list) or not body["choices"]:
                raise ValueError("Invalid choices")
            choice = body["choices"][0]
            if not isinstance(choice, dict) or not isinstance(choice.get("message"), dict):
                raise ValueError("Invalid choice or message")
            if choice.get("finish_reason") == "length":
                raise FixmarkError("Model response was truncated by the provider.")
            content = parse_object(choice["message"]["content"])
            usage = body.get("usage") or {}
            if not isinstance(usage, dict):
                usage = {}
        except (ValueError, UnicodeError, KeyError, IndexError, TypeError, RecursionError) as exc:
            raise FixmarkError("Model endpoint returned an invalid completion envelope.") from exc

        def count(key):
            value = usage.get(key)
            return value if type(value) is int and value >= 0 else None

        return {"content": content,
                "usage": {"input_tokens": count("prompt_tokens"), "output_tokens": count("completion_tokens")},
                "elapsed_seconds": time.perf_counter() - start}
