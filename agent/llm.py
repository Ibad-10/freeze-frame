"""LLM provider switch: LLM_PROVIDER=mistral|anthropic (default mistral). One traced generation per call."""
import json
import logging
import os
import time

import config
from agent import tracing

log = logging.getLogger("llm")

MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "mistral-medium-latest")


def provider() -> str:
    p = (os.getenv("LLM_PROVIDER") or "mistral").lower()
    if p == "mistral" and not config.env("MISTRAL_API_KEY"):
        p = "anthropic"
    return p


def model_name() -> str:
    return MISTRAL_MODEL if provider() == "mistral" else config.PUNDIT_MODEL


def available() -> bool:
    return bool(config.env("MISTRAL_API_KEY") if provider() == "mistral" else config.env("ANTHROPIC_API_KEY"))


_clients = {}


def _mistral():
    if "mistral" not in _clients:
        from mistralai.client import Mistral

        _clients["mistral"] = Mistral(api_key=config.env("MISTRAL_API_KEY"), timeout_ms=45000)
    return _clients["mistral"]


def _anthropic():
    if "anthropic" not in _clients:
        import anthropic

        kw = {"api_key": config.env("ANTHROPIC_API_KEY"), "max_retries": 1, "timeout": 45}
        if config.env("ANTHROPIC_BASE_URL"):
            kw["base_url"] = config.env("ANTHROPIC_BASE_URL")
        _clients["anthropic"] = anthropic.Anthropic(**kw)
    return _clients["anthropic"]


def call_tool(name: str, system: str, messages: list, tool: dict, span_name: str = "llm.pundit",
              max_tokens: int = 2500) -> dict:
    """Ask the model to call `tool` once; return its arguments as a dict."""
    model = model_name()
    with tracing.span(span_name, as_type="generation", input=[{"role": "system", "content": system}] + messages,
                      model=model, metadata={"provider": provider(), "tool": tool["name"]}) as sp:
        t0 = time.perf_counter()
        if provider() == "mistral":
            r = _mistral().chat.complete(
                model=model, max_tokens=max_tokens, temperature=0.4,
                messages=[{"role": "system", "content": system}] + messages,
                tools=[{"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                                         "parameters": tool["input_schema"]}}],
                tool_choice="any")
            msg = r.choices[0].message
            calls = msg.tool_calls or []
            if not calls:
                raise RuntimeError(f"no {tool['name']} tool call (finish={r.choices[0].finish_reason})")
            args = calls[0].function.arguments
            out = json.loads(args) if isinstance(args, str) else dict(args)
            usage = {"input": r.usage.prompt_tokens, "output": r.usage.completion_tokens} if r.usage else None
            stop = r.choices[0].finish_reason
        else:
            r = _anthropic().messages.create(model=model, max_tokens=max_tokens, system=system, messages=messages,
                                             tools=[tool], tool_choice={"type": "auto"})
            if r.stop_reason == "refusal":
                raise RuntimeError("model refused")
            block = next((b for b in r.content if getattr(b, "type", "") == "tool_use" and b.name == tool["name"]), None)
            if block is None:
                raise RuntimeError(f"no {tool['name']} tool call (stop_reason={r.stop_reason})")
            out = dict(block.input)
            usage = {"input": r.usage.input_tokens, "output": r.usage.output_tokens} if r.usage else None
            stop = r.stop_reason
        ms = round((time.perf_counter() - t0) * 1000)
        sp.update(output=out, usage_details=usage, metadata={"ms": ms, "stop_reason": str(stop), "provider": provider()})
        return out
