# Configuration and bounds

Fixmark reads process variables and an optional `--env-file`. It does not search for `.env` automatically. Env files accept `KEY=value`, optional `export`, and quoted values. They do not execute commands or expand `$VARIABLES`.

| Setting | Names, highest priority first |
| --- | --- |
| Endpoint | `FIXMARK_BASE_URL`, `MODEL_BASE_URL`, `OPENAI_BASE_URL` |
| Model | `FIXMARK_MODEL`, `MODEL_NAME`, `OPENAI_MODEL` |
| Key | `FIXMARK_API_KEY`, `MODEL_API_KEY`, `OPENAI_API_KEY` |

For the same variable name, the process environment overrides the file. Alias priority then applies to the merged nonempty values. A model name is required; the endpoint defaults to `https://api.openai.com/v1`. Set the endpoint explicitly to choose the service receiving your source. The API key may be empty for local endpoints. The endpoint is an HTTP(S) base URL; Fixmark appends `/chat/completions` unless it already ends with that path. Embedded credentials, queries and fragments are rejected. Redirects are not followed, so authorization is not forwarded to another endpoint.

Source and prompts go to the explicitly configured endpoint. Reports omit API keys and endpoint configuration. The optional comparison runner saves full request messages, which contain source; share them only when that source can be shared. The bundled examples contain original synthetic source only.

## Defaults and hard limits

| Resource | Bound |
| --- | --- |
| Seed | One parent; 64 KiB diff |
| Source inventory | 2,000 supported source files; 512 KiB per file |
| Git command output | 8 MiB |
| Source read window | 200 lines and 24,000 characters |
| Search results | 100 matches per search |
| CLI scan | 20 candidates and six model turns per candidate by default |
| HTTP | 512 KiB request; 2 MiB response; 60-second total network deadline per request |

`scan` and `demo` accept `--max-candidates` and `--max-turns`. These bound work, not elapsed runtime or cost. One model turn may request one read tool. Tokens are measured from provider usage; absent usage stays `null`.

The HTTP deadline bounds the caller's wait across connection setup, response headers and body, including peers that keep sending small fragments. Expiration shuts down opened sockets. An operating-system DNS lookup cannot be forcibly interrupted and may finish in a daemon thread after the caller returns.

Supported source extensions and exact implementation limits are defined in [repository.py](../fixmark/repository.py). Unsupported files are listed as skipped. Size, count, encoding and retrieval failures can make coverage incomplete. Literal-anchor search may miss code even when enumerated candidate coverage is complete.

## Installation troubleshooting

TLS verification stays enabled. If Python cannot find a trusted certificate bundle, configure the interpreter or `SSL_CERT_FILE` to point to a trusted bundle; do not disable verification.

Some external drives create AppleDouble `._*` sidecars. Build from a clean checkout on a native filesystem if those files appear in packaging input; exclude sidecars when copying source. The release wheel is checked for sidecars and installed outside the source checkout.
