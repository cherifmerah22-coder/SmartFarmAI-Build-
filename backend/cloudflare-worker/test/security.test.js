import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

let ipCounter = 1;
const request = (path, init = {}) => {
  const headers = new Headers(init.headers || {});
  if (!headers.has("CF-Connecting-IP")) {
    headers.set("CF-Connecting-IP", `198.51.100.${ipCounter++}`);
  }
  return new Request("https://worker.test" + path, { ...init, headers });
};
const envWithAI = (run = async () => ({ response: "أهلاً بك في SmartFarmAI." })) => ({
  AI: { run },
});

test("health endpoint reports Workers AI binding without exposing secrets", async () => {
  const response = await worker.fetch(request("/health"), envWithAI());
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.equal(body.ok, true);
  assert.equal(body.configured, true);
  assert.equal(body.provider, "Cloudflare Workers AI");
  assert.equal(JSON.stringify(body).includes("API_KEY"), false);
});

test("health endpoint clearly reports missing AI binding", async () => {
  const response = await worker.fetch(request("/health"), {});
  assert.equal(response.status, 200);
  assert.equal((await response.json()).configured, false);
});

test("unknown routes return 404 and OPTIONS preflight returns 204", async () => {
  assert.equal((await worker.fetch(request("/missing"), envWithAI())).status, 404);
  assert.equal((await worker.fetch(request("/v1/chat", { method: "OPTIONS" }), {})).status, 204);
});

test("chat accepts a valid public request and returns Workers AI response", async () => {
  let calledModel = "";
  let calledInput;
  const env = envWithAI(async (model, input) => {
    calledModel = model;
    calledInput = input;
    return { response: "افحص الجذور والتربة قبل اتخاذ القرار." };
  });
  const response = await worker.fetch(request("/v1/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: "ما أعراض تعفن الجذور؟" }),
  }), env);
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.equal(body.reply, "افحص الجذور والتربة قبل اتخاذ القرار.");
  assert.equal(calledModel, "@cf/google/gemma-4-26b-a4b-it");
  assert.equal(calledInput.messages.at(-1).content, "ما أعراض تعفن الجذور؟");
  assert.equal(calledInput.max_tokens, 900);
  assert.deepEqual(calledInput.chat_template_kwargs, { enable_thinking: false });
});

test("chat rejects malformed JSON and empty messages", async () => {
  assert.equal((await worker.fetch(request("/v1/chat", {
    method: "POST", body: "{",
  }), envWithAI())).status, 400);
  assert.equal((await worker.fetch(request("/v1/chat", {
    method: "POST", body: JSON.stringify({ message: "  " }),
  }), envWithAI())).status, 400);
});

test("chat rejects oversized declared and actual payloads", async () => {
  assert.equal((await worker.fetch(request("/v1/chat", {
    method: "POST", headers: { "Content-Length": "12001" }, body: "{}",
  }), envWithAI())).status, 413);
  const oversized = JSON.stringify({ message: "x".repeat(12001) });
  assert.equal((await worker.fetch(request("/v1/chat", {
    method: "POST", body: oversized,
  }), envWithAI())).status, 413);
});

test("chat returns a clear error when Workers AI binding is missing", async () => {
  const response = await worker.fetch(request("/v1/chat", {
    method: "POST", body: JSON.stringify({ message: "مرحبا" }),
  }), {});
  assert.equal(response.status, 503);
  assert.match((await response.json()).error, /غير مربوطة/);
});

test("chat rejects an empty model response", async () => {
  const response = await worker.fetch(request("/v1/chat", {
    method: "POST", body: JSON.stringify({ message: "مرحبا" }),
  }), envWithAI(async () => ({ response: "" })));
  assert.equal(response.status, 502);
});

test("chat converts model quota errors to a rate-limit response", async () => {
  const response = await worker.fetch(request("/v1/chat", {
    method: "POST", body: JSON.stringify({ message: "مرحبا" }),
  }), envWithAI(async () => { throw new Error("daily free allocation exceeded limit"); }));
  assert.equal(response.status, 429);
});

test("per-IP cooldown rejects a second immediate request from the same IP", async () => {
  const ip = "203.0.113.240";
  const send = () => worker.fetch(request("/v1/chat", {
    method: "POST",
    headers: { "CF-Connecting-IP": ip },
    body: JSON.stringify({ message: "مرحبا" }),
  }), envWithAI());
  assert.equal((await send()).status, 200);
  assert.equal((await send()).status, 429);
});

test("vision endpoint validates image data before calling the vision model", async () => {
  const invalid = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "https://example.com/photo.jpg" }),
  }), envWithAI());
  assert.equal(invalid.status, 400);
});
test("vision endpoint sends an image to the documented Cloudflare vision model", async () => {
  let calledModel = "";
  let calledInput;
  const response = await worker.fetch(request("/v1/vision", {
    method: "POST",
    body: JSON.stringify({ image: "data:image/jpeg;base64,/9j/4AAQSkZJRg==" }),
  }), envWithAI(async (model, input) => {
    calledModel = model; calledInput = input;
    return { response: "تظهر شجرة تفاح؛ توجد بقع محتملة على بعض الأوراق. يلزم فحص أقرب." };
  }));
  const body = await response.json();
  assert.equal(response.status, 200);
  assert.equal(calledModel, "@cf/meta/llama-3.2-11b-vision-instruct");
  assert.equal(calledInput.messages.at(-1).content[0].type, "text");
  assert.equal(calledInput.messages.at(-1).content[1].type, "image_url");
  assert.equal(calledInput.messages.at(-1).content[1].image_url.url, "data:image/jpeg;base64,/9j/4AAQSkZJRg==");
  assert.equal("image" in calledInput, false);
  assert.match(body.reply, /شجرة تفاح/);
});
test("vision endpoint rejects oversized image payloads", async () => {
  const response = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "data:image/jpeg;base64," + "A".repeat(6_000_001) }),
  }), envWithAI());
  assert.equal(response.status, 413);
});

test("vision endpoint clearly reports missing Workers AI binding", async () => {
  const response = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "data:image/jpeg;base64,/9j/4AAQSkZJRg==" }),
  }), {});
  assert.equal(response.status, 503);
  assert.match((await response.json()).error, /غير مربوطة/);
});

test("vision endpoint explains that Meta license acceptance is required", async () => {
  const response = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "data:image/jpeg;base64,/9j/4AAQSkZJRg==" }),
  }), envWithAI(async () => { throw new Error("You must agree to the license and acceptable use policy"); }));
  assert.equal(response.status, 503);
  assert.match((await response.json()).error, /قبول ترخيص Meta/);
});

test("vision endpoint maps model quota exhaustion to a retryable limit response", async () => {
  const response = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "data:image/jpeg;base64,/9j/4AAQSkZJRg==" }),
  }), envWithAI(async () => { throw new Error("daily free allocation exceeded limit"); }));
  assert.equal(response.status, 429);
  assert.match((await response.json()).error, /الحصة/);
});

test("vision endpoint rejects unsupported image MIME types and malformed base64", async () => {
  const unsupported = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "data:image/gif;base64,R0lGODlh" }),
  }), envWithAI());
  assert.equal(unsupported.status, 400);
  const malformed = await worker.fetch(request("/v1/vision", {
    method: "POST", body: JSON.stringify({ image: "data:image/jpeg;base64,not base64!" }),
  }), envWithAI());
  assert.equal(malformed.status, 400);
});
