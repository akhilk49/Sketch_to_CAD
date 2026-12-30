"""Anthropic Claude adapter for experimental CAD scripting and repair.

Produces review data only; never executes model output. Guarantees: explicit
per-request consent, the exact reviewed drawing bytes, one attempt with no
automatic retries or fallbacks, redacted errors, and the shared restricted-script
schema, parser (script_prompt.py) and repair contract (ai_repair.py).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time

from .ai_common import (MAX_OUTPUT_TOKENS, REQUEST_TIMEOUT_SECONDS, ProposalRejected, read_verified_image,
                        rejection_reason, settings)
from .script_prompt import (add_measurement_evidence, measured_prompt, normalize_script_response,
                            script_response_schema)
from .interpretation import DrawingSource, Interpretation

DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
# Anthropic refused before producing a reply: rate/spend limit (429), unavailable (503), overloaded (529).
CLAUDE_BUSY_CODES = {429, 503, 529}
# Models that accept output_config.effort (current generation and Opus/Sonnet 4.6+).
_EFFORT_PREFIXES = ("claude-opus-5", "claude-sonnet-5", "claude-haiku-5", "claude-fable-5",
                    "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6", "claude-sonnet-4-6")


def claude_schema(schema):
    """Express JSON-schema type unions as anyOf, which Claude structured outputs support."""
    if isinstance(schema, list):
        return [claude_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    converted = {key: claude_schema(value) for key, value in schema.items()}
    if isinstance(converted.get("type"), list):
        types = converted.pop("type")
        description = converted.pop("description", None)
        converted = {"anyOf": [{"type": kind, **converted} if kind != "null" else {"type": "null"} for kind in types]}
        if description:
            converted["description"] = description
    return converted


def safe_claude_error(error: Exception, api_key: str) -> str:
    """Keep Anthropic's explanation; never stringify headers, requests or response objects."""
    import anthropic
    if isinstance(error, (anthropic.APITimeoutError, TimeoutError)):
        return (f"Claude did not answer within {REQUEST_TIMEOUT_SECONDS} seconds, so the request was abandoned. "
                "It may still have used tokens. No geometry generated; no mock fallback was used.")
    if isinstance(error, anthropic.APIConnectionError):
        return "Could not reach Anthropic (network error). No geometry generated; no mock fallback was used."
    code = getattr(error, "status_code", None)
    status = code if isinstance(code, int) else "unavailable"
    detail = ""
    body = getattr(error, "body", None)
    if isinstance(body, dict) and isinstance(body.get("error"), dict) and isinstance(body["error"].get("message"), str):
        detail = body["error"]["message"]
    if detail:
        if api_key:
            detail = detail.replace(api_key, "[REDACTED]")
        detail = re.sub(r"sk-ant-[A-Za-z0-9_-]+", "[REDACTED]", detail)
        detail = re.sub(r"(?i)(?:x-api-key|api[_-]?key|authorization)\s*[:=]\s*[^\s,;]+", "[credential omitted]", detail)
        detail = re.sub(r"https?://\S+", "[URL omitted]", detail)
        detail = " ".join(detail.split())[:1200]
    explanation = f" Anthropic says: {detail}" if detail else " Check the model, key, credit balance and network."
    return f"Claude request failed (status {status}).{explanation} No geometry generated; no mock fallback was used."


def check_key(api_key: str, client_factory=None, note: str = "") -> None:
    """Free call (lists models, no inference). Raises only when the key is refused or Anthropic cannot be reached."""
    import anthropic
    try:
        (client_factory or anthropic.Anthropic)(api_key=api_key, timeout=20, max_retries=0).models.list(limit=1)
    except anthropic.APIConnectionError:
        raise ValueError("Could not reach Anthropic in a free check. Check the internet connection." + note) from None
    except Exception as error:
        if getattr(error, "status_code", None) == 401:
            raise ValueError("Anthropic rejected the saved API key. Save a working key with "
                             "scripts/configure_claude.py." + note) from None
        # Anything else says nothing about the key; a real request will report its own error.


class ClaudeScriptProvider:
    provider_name = "Anthropic"
    label = "claude-script"

    def __init__(self, *, allow_api: bool = False, model: str | None = None, client_factory=None, measurements=None,
                 description=None):
        if not allow_api:
            raise ValueError("Explicit consent to upload this drawing and make a billable Claude request is required.")
        self.measurements = measurements  # optional result of sketch_measure.measure_drawing
        # optional (PartDescription, revision, author) the user confirmed in the describe-first step
        self.description = description
        config = settings()
        self.api_key = config.get("ANTHROPIC_API_KEY", "")
        if not self.api_key:
            raise ValueError("Claude API key is not configured. Run scripts/configure_claude.py locally.")
        self.model = model or config.get("CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL)
        if not re.fullmatch(r"claude-[a-z0-9.-]{1,60}", self.model):
            raise ValueError("Invalid Claude model ID.")
        self.client_factory = client_factory
        self.last_request_metrics = {}

    def request_prompt(self):
        from .part_description import script_block
        return measured_prompt(self.measurements) + (script_block(self.description[0]) if self.description else "")

    def request_schema(self):
        return claude_schema(script_response_schema())

    def effort(self):
        return "high"

    def extra_images(self):
        return []

    def normalize(self, text):
        proposal = normalize_script_response(text, self.model, provider_prefix=self.label, evidence_source="claude_vision")
        proposal = add_measurement_evidence(proposal, self.measurements)
        if self.description:
            from .part_description import evidence_lines
            data = proposal.model_dump(mode="json")
            data["evidence"] = ([{"field_pointer": "/plan", "description": line, "source": "part_description"}
                                 for line in evidence_lines(*self.description)] + data["evidence"])[:100]
            proposal = Interpretation.model_validate(data)
        return proposal

    def request_content(self, content, mime):
        blocks = [{"type": "image", "source": {"type": "base64", "media_type": mime,
                                               "data": base64.standard_b64encode(content).decode("ascii")}}]
        for extra in self.extra_images():
            blocks.append({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                       "data": base64.standard_b64encode(extra).decode("ascii")}})
        return blocks + [{"type": "text", "text": self.request_prompt()}]

    def output_config(self, schema):
        config = {"format": {"type": "json_schema", "schema": schema}}
        if self.model.startswith(_EFFORT_PREFIXES):
            config["effort"] = self.effort()
        return config

    def interpret(self, drawing: DrawingSource) -> Interpretation:
        import anthropic
        content, mime = read_verified_image(drawing)
        schema = self.request_schema()
        fingerprints = {"prompt_sha256": hashlib.sha256(self.request_prompt().encode()).hexdigest(),
                        "response_schema_sha256": hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()}
        factory = self.client_factory or anthropic.Anthropic
        started = time.perf_counter()
        try:
            # max_retries=0: one explicit consent buys exactly one request, never a hidden retry.
            client = factory(api_key=self.api_key, timeout=REQUEST_TIMEOUT_SECONDS, max_retries=0)
            response = client.messages.create(
                model=self.model, max_tokens=MAX_OUTPUT_TOKENS,
                messages=[{"role": "user", "content": self.request_content(content, mime)}],
                output_config=self.output_config(schema))
        except Exception as error:
            code = getattr(error, "status_code", None)
            busy = isinstance(code, int) and code in CLAUDE_BUSY_CODES
            dropped = isinstance(error, anthropic.APIConnectionError) and not isinstance(error, anthropic.APITimeoutError)
            self.last_request_metrics = {**fingerprints, "model": self.model, "elapsed_seconds": time.perf_counter()-started,
                                         "status": "provider_unavailable" if busy else "connection_dropped" if dropped
                                         else "key_rejected" if code == 401 else "failed",
                                         **({"http_status": code} if isinstance(code, int) else {})}
            raise ValueError(safe_claude_error(error, self.api_key)) from None
        self.last_request_metrics = {**fingerprints, "model": self.model, "elapsed_seconds": time.perf_counter()-started,
                                     "status": "response_received"}
        usage = getattr(response, "usage", None)
        for name in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            value = getattr(usage, name, None)
            if type(value) is int and 0 <= value <= 1_000_000_000:
                self.last_request_metrics[name] = value
        stop = getattr(response, "stop_reason", None)
        if isinstance(stop, str) and len(stop) < 40:
            self.last_request_metrics["finish_reason"] = stop
        try:
            if stop == "refusal":
                details = getattr(response, "stop_details", None)
                category = getattr(details, "category", None)
                raise ProposalRejected("Claude declined this request"
                                       + (f" (category: {category})" if isinstance(category, str) and category.isidentifier() else "")
                                       + ". No fallback model was tried.")
            if stop == "max_tokens":
                used = self.last_request_metrics.get("output_tokens")
                raise ProposalRejected(f"the reply hit the {MAX_OUTPUT_TOKENS}-token output limit and was cut off"
                                       + (f" ({used} output tokens including thinking)" if used else "") + ".")
            text = next((block.text for block in response.content if getattr(block, "type", None) == "text"), None)
            return self.normalize(text)
        except (ValueError, TypeError, KeyError, AttributeError) as error:
            reason = rejection_reason(error)
            if reason is None:
                raise ValueError("Claude did not return a usable structured interpretation. No geometry was generated.") from None
            self.last_request_metrics.update(status="rejected", rejection_reason=reason[:500])
            raise ValueError(f"Claude replied, but the proposal was rejected: {reason} "
                             "Nothing was applied and no geometry was generated.") from None


class ClaudeRepairProvider(ClaudeScriptProvider):
    label = "claude-script"

    def __init__(self, *, context, model_views=None, fidelity_overlay=None, **kwargs):
        super().__init__(**kwargs)
        self.context = context
        self.model_views = model_views
        self.fidelity_overlay = fidelity_overlay  # only ever produced together with model_views

    def check_key(self):
        """Free call (lists models, no inference): a dead key or connection must not cost a repair attempt."""
        check_key(self.api_key, self.client_factory, " No repair request was sent.")

    def request_prompt(self):
        from .ai_repair import repair_prompt
        return repair_prompt(self.context)

    def effort(self):
        # Repairs are targeted fixes of an existing script; keep latency and cost down.
        return "medium"

    def extra_images(self):
        return [image for image in (self.model_views, self.fidelity_overlay) if image is not None]

    def normalize(self, text):
        from .ai_repair import finish_repair_proposal
        proposal = normalize_script_response(text, self.model, provider_prefix="claude-script", evidence_source="claude_vision")
        return finish_repair_proposal(proposal, self.context, f"claude-script-repair:{self.model}")


class ClaudeDescribeProvider(ClaudeScriptProvider):
    """First request of the describe-first flow: what the part is, no CAD code."""
    label = "claude-describe"

    def request_prompt(self):
        from .part_description import description_prompt
        from .sketch_measure import measurement_prompt
        return description_prompt() + (measurement_prompt(self.measurements) if self.measurements else "")

    def request_schema(self):
        from .part_description import description_schema
        return claude_schema(description_schema())

    def normalize(self, text):
        from .part_description import normalize_description
        return normalize_description(text)
