"""Langfuse tracing (SDK v3+ OTel API). A silent no-op until LANGFUSE_* keys exist.

trace("moment.analyze", tags=[...]) opens one trace; span("ch.query", input=...) nests inside it.
"""
import contextlib
import logging
import threading

import config

log = logging.getLogger("tracing")
_lf = None
_ready = False
_lock = threading.Lock()


def _client():
    global _lf, _ready
    if _ready:
        return _lf
    with _lock:
        if _ready:
            return _lf
        _ready = True
        if not config.langfuse_configured():
            log.info("tracing: no-op (Langfuse keys blank)")
            return None
        try:
            import os

            if config.env("LANGFUSE_BASE_URL") and not os.getenv("LANGFUSE_HOST"):
                os.environ["LANGFUSE_HOST"] = config.env("LANGFUSE_BASE_URL")
            from langfuse import get_client

            _lf = get_client()
            try:
                from opentelemetry.instrumentation.anthropic import AnthropicInstrumentor

                AnthropicInstrumentor().instrument()
            except Exception as e:  # noqa: BLE001
                log.warning("anthropic instrumentation off: %s", e)
            log.info("tracing: Langfuse on")
        except Exception as e:  # noqa: BLE001
            log.warning("tracing: Langfuse init failed, no-op: %s", e)
            _lf = None
    return _lf


def enabled() -> bool:
    return _client() is not None


class _Null:
    trace_id = None
    url = None
    id = None

    def update(self, **_):
        return self

    def score(self, **_):
        return self


class _Handle:
    def __init__(self, obs, lf):
        self.obs, self.lf = obs, lf
        self.trace_id = getattr(obs, "trace_id", None)
        self.id = getattr(obs, "id", None)
        try:
            self.url = lf.get_trace_url(trace_id=self.trace_id)
        except Exception:  # noqa: BLE001
            self.url = None

    def update(self, **kw):
        try:
            self.obs.update(**kw)
        except Exception as e:  # noqa: BLE001
            log.debug("span update failed: %s", e)
        return self


@contextlib.contextmanager
def trace(name: str, tags=None, metadata=None, input=None, session_id=None, as_type="agent"):
    lf = _client()
    if lf is None:
        yield _Null()
        return
    from langfuse import propagate_attributes

    md = {k: str(v) for k, v in (metadata or {}).items()}
    with lf.start_as_current_observation(name=name, as_type=as_type, input=input) as obs:
        with propagate_attributes(trace_name=name, tags=[str(t) for t in (tags or [])], metadata=md,
                                  session_id=str(session_id) if session_id else None):
            yield _Handle(obs, lf)


@contextlib.contextmanager
def span(name: str, input=None, as_type: str = "span", **kw):
    lf = _client()
    if lf is None:
        yield _Null()
        return
    try:
        cm = lf.start_as_current_observation(name=name, as_type=as_type, input=input, **kw)
        obs = cm.__enter__()
    except Exception as e:  # noqa: BLE001
        log.debug("span start failed: %s", e)
        yield _Null()
        return
    exc = (None, None, None)
    try:
        yield _Handle(obs, lf)
    except BaseException as e:
        exc = (type(e), e, e.__traceback__)
        raise
    finally:
        cm.__exit__(*exc)


def current_trace_id():
    lf = _client()
    if lf is None:
        return None
    try:
        return lf.get_current_trace_id()
    except Exception:  # noqa: BLE001
        return None


def trace_url(trace_id):
    lf = _client()
    if lf is None or not trace_id:
        return None
    try:
        return lf.get_trace_url(trace_id=trace_id)
    except Exception:  # noqa: BLE001
        return None


def score(name: str, value, trace_id=None, comment=None, data_type="NUMERIC"):
    lf = _client()
    if lf is None or not trace_id:
        return
    try:
        lf.create_score(name=name, value=value, trace_id=trace_id, comment=comment, data_type=data_type)
    except Exception as e:  # noqa: BLE001
        log.debug("score failed: %s", e)


def flush():
    lf = _client()
    if lf is not None:
        try:
            lf.flush()
        except Exception:  # noqa: BLE001
            pass
