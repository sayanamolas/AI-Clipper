"""LLM providers: Claude API or a free local model through Ollama."""
import json
import os
import re
import urllib.request

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "ollama": "llama3.1:8b"}


def complete(prompt, provider="anthropic", model=None, max_tokens=4000):
    model = model or DEFAULT_MODELS[provider]
    if provider == "anthropic":
        import anthropic  # reads ANTHROPIC_API_KEY
        msg = anthropic.Anthropic().messages.create(
            model=model, max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}])
        return "".join(b.text for b in msg.content if b.type == "text")
    if provider == "ollama":
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
        body = json.dumps({"model": model, "prompt": prompt, "stream": False,
                           "options": {"num_ctx": 16384, "temperature": 0.3}}).encode()
        req = urllib.request.Request(f"{host}/api/generate", body,
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.load(r)["response"]
    raise ValueError(f"Unknown provider: {provider}")


def json_array(text):
    """Pull the first JSON array out of a model reply (tolerates ``` fences)."""
    text = re.sub(r"```(?:json)?", "", text)
    a, b = text.find("["), text.rfind("]")
    if a < 0 or b < a:
        raise ValueError("No JSON array in model output")
    return json.loads(text[a:b + 1])
