#!/usr/bin/env python3
"""Static guardrails for the free Cloudflare Workers AI backend."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
base = root / "backend/cloudflare-worker"
index = (base / "src/index.js").read_text(encoding="utf-8")
readme = (base / "README.md").read_text(encoding="utf-8")
wrangler = (base / "wrangler.toml.example").read_text(encoding="utf-8")

checks = {
    "Cloudflare Workers AI binding is used": "env.AI.run(MODEL" in index,
    "free Workers AI model is configured": '"@cf/meta/llama-3.2-3b-instruct"' in index,
    "chat route is implemented": 'url.pathname !== "/v1/chat"' in index,
    "health route reports binding availability": 'url.pathname === "/health"' in index and "Boolean(env.AI)" in index,
    "request payload is bounded": "raw.length > 12000" in index and "message.length > 8000" in index,
    "empty model responses are rejected": "if (!reply)" in index,
    "quota errors are handled without paid-provider fallback": "free allocation" in index and "429" in index,
    "farm advice forbids autonomous physical control": "ولا تتحكم بالمضخة أو الصمامات أو الرش" in index,
    "Workers AI binding is declared in Wrangler": '[ai]' in wrangler and 'binding = "AI"' in wrangler,
    "README documents the free Workers AI service": "Cloudflare Workers AI" in readme and "10,000 Neurons" in readme,
    "no OpenAI key or bearer-token dependency remains": "OPENAI_API_KEY" not in index and "APP_ACCESS_TOKEN" not in index and "Authorization: Bearer" not in index,
}
failed = [name for name, ok in checks.items() if not ok]
for name, ok in checks.items():
    print(("PASS " if ok else "FAIL ") + name)
if failed:
    sys.exit("Cloud AI static checks failed: " + "; ".join(failed))
