# SmartFarmAI Cloud AI backend

This Cloudflare Worker uses Cloudflare Workers AI through the `AI` binding. It does not call OpenAI and does not require an OpenAI API key, prepaid API credits, or an app bearer token.

## Free usage

Cloudflare Workers AI currently includes a free daily allocation of 10,000 Neurons on the Workers Free plan. The allowance resets daily at 00:00 UTC. Requests stop after the free daily allocation is consumed; the Worker does not intentionally switch to a paid provider or paid API. Check Cloudflare's current pricing and model restrictions before relying on the service.

The configured text model is `@cf/google/gemma-4-26b-a4b-it`. The previous `@cf/meta/llama-3.2-3b-instruct` model was deprecated by Cloudflare on November 20, 2026 and no longer returns responses.

## Deploy

1. Ensure the Cloudflare account has Workers AI available.
2. The Wrangler config `wrangler.toml.example` includes the required `[ai]` binding.
3. For GitHub Actions deployment, configure only these repository Actions secrets:
   - `CLOUDFLARE_API_TOKEN` — token with permission to edit/deploy Workers.
   - `CLOUDFLARE_ACCOUNT_ID` — Cloudflare account ID.
4. Run **Actions → Deploy SmartFarmAI Cloud AI** manually.

The workflow runs backend tests, then deploys the Worker. It no longer reads or uploads `OPENAI_API_KEY` or `APP_ACCESS_TOKEN`.

## One-time Llama Vision license acknowledgement

The Worker includes a protected administrative endpoint at `POST /admin/accept-llama-license`. It forwards the exact `{"prompt":"agree"}` request to Cloudflare's documented Workers AI REST API. It is disabled until these three Worker secrets are configured in **Cloudflare Dashboard → Workers & Pages → smartfarmai-cloud-ai → Settings → Variables and Secrets**:

- `AGREEMENT_ADMIN_SECRET` — a long random value you create and keep private; used only to protect this endpoint.
- `CLOUDFLARE_ACCOUNT_ID` — the account ID for the same Cloudflare account that owns this Worker.
- `CLOUDFLARE_AI_RUN_TOKEN` — a separate Cloudflare API token with permission to run Workers AI. Do not reuse or expose the GitHub deployment token.

After setting the secrets, call the endpoint once with an HTTP POST and `Authorization: Bearer <AGREEMENT_ADMIN_SECRET>`. Never put these values in the app, GitHub source, or a public message. A successful Cloudflare response confirms the acknowledgement; only then test `POST /v1/vision` again.

## Endpoints

- `GET /health` reports whether the Workers AI binding is available.
- `POST /v1/chat` accepts JSON `{"message":"..."}` and returns `{"reply":"...","model":"..."}`.
- `POST /v1/vision` accepts a base64 data URI in `image` (JPEG/PNG/WebP, maximum about 4 MB after compression) and an optional `prompt`; it uses `@cf/meta/llama-3.2-11b-vision-instruct` to analyze one still image. The first use requires accepting Meta's license/acceptable-use policy for that model in the Cloudflare account. This model has separate usage pricing; do not assume that text-model free allocation covers vision requests. Check the Cloudflare dashboard/pricing before enabling repeated or scheduled analysis.

The public endpoint has a basic per-IP cooldown and request-size limits. Configure a Cloudflare edge rate-limiting rule before broad public distribution. The daily free AI allocation is shared by the Cloudflare account and can be exhausted by aggregate usage.
