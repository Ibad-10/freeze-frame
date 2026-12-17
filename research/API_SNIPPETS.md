# API snippets (checked 17 Dec 2026 via Context7 / claude-api skill; not yet run)

## Modal Sandboxes
```python
import modal
app = modal.App.lookup("moment-machine-sbx", create_if_missing=True)
image = modal.Image.debian_slim().pip_install("numpy", "pandas", "clickhouse-connect")
sb = modal.Sandbox.create(app=app, image=image, timeout=300, idle_timeout=60,
    secrets=[modal.Secret.from_name("moment-machine-ro")],  # read-only ClickHouse user
    block_network=True)          # or outbound_policy (below); gpu="L4" also allowed
p = sb.exec("python", "-c", code)
out = p.stdout.read(); p.wait(); rc = p.returncode
sb.terminate()
```
Network allowlist (old outbound_*_allowlist deprecated):
```python
policy = modal.OutboundPolicy(routes=[
    modal.OutboundRoute.tls(domains=["<clickhouse-host>"]),
    modal.OutboundRoute.any().block(),   # last route must be any()
])
sb = modal.Sandbox.create("sleep", "infinity", app=app, image=image, outbound_policy=policy)
```
Snapshot: `img = sb.snapshot_filesystem()` then `modal.Sandbox.create(image=img, app=app)`.
Code-interpreter example: https://modal.com/docs/examples/simple_code_interpreter

## Modal functions / endpoints
Current names: `@modal.fastapi_endpoint`, `@modal.asgi_app`, `@modal.concurrent(max_inputs=N)`, `@modal.enter`, `min_containers`, `scaledown_window`.
```python
app = modal.App("moment-machine", image=modal.Image.debian_slim().pip_install("fastapi[standard]"))

@app.function(gpu="L4")
def f(x): return x * 2          # list(f.map(range(100)))  order_outputs=False optional; f.starmap

@app.cls(gpu="L4", min_containers=0, scaledown_window=300)
class Model:
    @modal.enter()
    def load(self): ...
    @modal.method()
    def predict(self, x): ...

@app.function()
@modal.concurrent(max_inputs=100)
@modal.asgi_app()
def api():
    from fastapi import FastAPI
    web = FastAPI()
    return web                   # SSE: StreamingResponse(gen(), media_type="text/event-stream")
```

## clickhouse-connect
```python
import clickhouse_connect
c = clickhouse_connect.get_client(host=HOST, port=8443, username=USER, password=PW, secure=True)
c.insert_df("frames", df, settings={"async_insert": 1, "wait_for_async_insert": 0})
c.insert("frames", rows, column_names=[...])
df = c.query_df("SELECT ...")
```
Live views: use refreshable MVs `CREATE MATERIALIZED VIEW m REFRESH EVERY 10 SECOND TO tgt AS SELECT ...` or poll every 1-2 s. Don't use LIVE VIEW (experimental).

## Langfuse v3
```python
from langfuse import observe, get_client
lf = get_client()   # LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY / LANGFUSE_BASE_URL (or HOST)

@observe()
def analyze(moment):
    lf.update_current_trace(name="moment.analyze", tags=["demo"], metadata={...})
    with lf.start_as_current_observation(name="ch.query", as_type="span") as sp:
        sp.update(output={"rows": 3})
    tid = lf.get_current_trace_id(); url = lf.get_trace_url(trace_id=tid)
lf.flush()
```
Anthropic auto-trace: `opentelemetry-instrumentation-anthropic`, `AnthropicInstrumentor().instrument()` after `get_client()`.
Read trace back: `GET {BASE_URL}/api/public/traces/{id}` basic auth (public, secret). Ingestion lag 15-30 s: for the "Why?" drawer, serve our own stored copy (draw_log in ClickHouse) and link the Langfuse URL.

## Anthropic
- Models: `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5` (no date suffix).
- No `budget_tokens`/temperature/top_p on 5.5 models; use `thinking={"type":"adaptive"}`, `output_config={"effort":"medium"}`.
- Forced `tool_choice` any/tool returns 400: use `auto` + `strict: true` tool, name it in the prompt.
- Structured output: `client.messages.parse(..., output_config={"format": {...}})`.
- Check `stop_reason == "refusal"`.

Unverified: Langfuse trace-fetch SDK method name; whether GPU sandboxes need `runtime="gvisor"`.
