"""Optional LLM title polish via any OpenAI-compatible endpoint.

Offline template titles are the default and the fallback on any failure —
the demand ranking never depends on a paid call.
"""
from __future__ import annotations
import json, logging, os, urllib.request
log = logging.getLogger("demandmine.llm")

def polish_title(title: str, evidence: list[str], *, opener=urllib.request.urlopen) -> str:
    key = os.environ.get("DEMANDMINE_LLM_API_KEY", "")
    base = os.environ.get("DEMANDMINE_LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("DEMANDMINE_LLM_MODEL", "")
    if not key or not model:
        return title
    payload = {"model": model, "temperature": 0.4, "messages": [
        {"role": "system", "content": "Rewrite as one honest Hinglish YouTube title, max 70 chars, no clickbait. Reply with the title only."},
        {"role": "user", "content": f"Draft: {title}\nViewer comments:\n" + "\n".join(evidence[:3])}]}
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with opener(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"].strip().strip('"')
        return text[:90] if text else title
    except Exception as exc:
        log.warning("LLM polish failed, keeping template title: %s", exc)
        return title
