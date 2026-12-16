"""Provider-agnostic structured-output layer.

Every AI call in the engine goes through `LLMClient.structured()`, which returns a
dict matching a JSON schema. Switching from Claude to OpenAI is a config change."""
import json
import time
from typing import Callable, Optional


class LLMError(Exception):
    pass


class LLMClient:
    name = "base"
    usage: dict = None   # model -> [input_tokens, output_tokens], measured from the API responses

    def _track(self, model, resp):
        u = getattr(resp, "usage", None)
        if u is None:
            return
        if self.usage is None:
            self.usage = {}
        t = self.usage.setdefault(model, [0, 0])
        t[0] += int(getattr(u, "input_tokens", 0) or getattr(u, "prompt_tokens", 0) or 0)
        t[1] += int(getattr(u, "output_tokens", 0) or getattr(u, "completion_tokens", 0) or 0)

    def structured(self, *, model: str, system: str, user: str,
                   tool_name: str, schema: dict, max_tokens: int = 2000) -> dict:
        raise NotImplementedError


class AnthropicClient(LLMClient):
    name = "anthropic"

    def __init__(self, api_key: str):
        import anthropic
        self._client = anthropic.Anthropic(api_key=api_key, max_retries=2)

    def chat(self, *, model, system, messages, tools, max_tokens=2000):
        """One turn of a tool-using conversation. Returns content blocks as plain dicts."""
        resp = self._client.messages.create(model=model, max_tokens=max(max_tokens, 8000), system=system,
                                            messages=messages, tools=tools)
        self._track(model, resp)
        blocks = []
        for b in resp.content:
            if b.type == "thinking":   # passed back unchanged on the next turn
                blocks.append({"type": "thinking", "thinking": b.thinking, "signature": b.signature})
            elif b.type == "redacted_thinking":
                blocks.append({"type": "redacted_thinking", "data": b.data})
            elif b.type == "text":
                blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": dict(b.input)})
        return blocks

    @staticmethod
    def supports_forced_tool(model: str) -> bool:
        # Sonnet 5.5, Opus 5.5 and the 5.1+ Fable and Mythos models return 400 on a forced tool_choice.
        return not any(m in model for m in ("sonnet-5-5", "opus-5-5", "fable", "mythos"))

    def structured(self, *, model, system, user, tool_name, schema, max_tokens=2000):
        tool = {"name": tool_name, "description": "Return the structured result.", "input_schema": schema}
        if self.supports_forced_tool(model):
            # Forced tool use = the model must answer in the schema.
            resp = self._client.messages.create(
                model=model, max_tokens=max_tokens, system=system,
                messages=[{"role": "user", "content": user}],
                tools=[tool], tool_choice={"type": "tool", "name": tool_name})
        else:
            # Newer models reject forced tool use. The tool stays optional, the prompt requires it,
            # and the caller's schema validation retries if the answer is missing or malformed.
            resp = self._client.messages.create(
                model=model, max_tokens=max(max_tokens, 16000),
                system=system + f"\n\nAlways answer by calling the {tool_name} tool exactly once.",
                messages=[{"role": "user", "content": user}],
                tools=[tool], tool_choice={"type": "auto"})
        self._track(model, resp)
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use":
                return dict(block.input)
        raise LLMError("No structured output returned")


class OpenAIClient(LLMClient):
    name = "openai"

    def __init__(self, api_key: str):
        from openai import OpenAI
        self._client = OpenAI(api_key=api_key, max_retries=2)

    def structured(self, *, model, system, user, tool_name, schema, max_tokens=2000):
        resp = self._client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            response_format={"type": "json_schema",
                             "json_schema": {"name": tool_name, "schema": schema}},
        )
        self._track(model, resp)
        return json.loads(resp.choices[0].message.content)


class FakeClient(LLMClient):
    """Used in tests only: returns whatever the handler computes."""
    name = "fake"

    def __init__(self, handler: Callable[..., dict]):
        self.handler = handler
        self.calls = 0

    def structured(self, **kwargs):
        self.calls += 1
        return self.handler(**kwargs)

    def chat(self, **kwargs):
        self.calls += 1
        return self.handler(**kwargs)


def make_client(provider: str, api_key: Optional[str]) -> Optional[LLMClient]:
    if not api_key:
        return None
    if provider == "anthropic":
        return AnthropicClient(api_key)
    if provider == "openai":
        return OpenAIClient(api_key)
    raise ValueError(f"Unknown provider: {provider}")


def call_with_validation(client: LLMClient, validate: Callable[[dict], list[str]],
                         retries: int = 1, **kwargs) -> tuple[Optional[dict], list[str]]:
    """Call the model; if the output fails validation, retry once with the errors.
    Returns (result or None, list of problems)."""
    problems: list[str] = []
    user = kwargs.pop("user")
    for attempt in range(retries + 1):
        prompt = user if attempt == 0 else (
            user + "\n\nYour previous answer had these problems, fix them:\n- " + "\n- ".join(problems))
        try:
            out = client.structured(user=prompt, **kwargs)
        except Exception as e:  # network, rate limit, malformed JSON
            problems = [f"API error: {e}"]
            time.sleep(1.5 * (attempt + 1))
            continue
        problems = validate(out)
        if not problems:
            return out, []
    return None, problems
