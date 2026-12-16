import { constantTimeEqual } from "./security.js";

// Best-effort per-isolate throttle; add a Cloudflare edge rate-limit rule for production.
const recentPublicRequests = new Map();
const MODEL = "@cf/meta/llama-3.2-3b-instruct";
const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Authorization, Content-Type",
  "Access-Control-Max-Age": "86400",
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...corsHeaders },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders });
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ ok: true, service: "SmartFarmAI Cloud AI", provider: "Cloudflare Workers AI", configured: Boolean(env.AI) });
    }
    if (request.method !== "POST" || url.pathname !== "/v1/chat") return json({ error: "Not found" }, 404);

    const ip = request.headers.get("CF-Connecting-IP") || "unknown";
    const now = Date.now();
    const last = recentPublicRequests.get(ip) || 0;
    if (now - last < 2500) return json({ error: "انتظر قليلاً قبل إرسال سؤال آخر." }, 429);
    recentPublicRequests.set(ip, now);
    if (recentPublicRequests.size > 5000) {
      for (const [key, value] of recentPublicRequests) if (now - value > 60000) recentPublicRequests.delete(key);
    }

    const length = Number(request.headers.get("Content-Length") || 0);
    if (length > 12000) return json({ error: "حجم السؤال أكبر من الحد المسموح." }, 413);
    let payload;
    try {
      const raw = await request.text();
      if (raw.length > 12000) return json({ error: "حجم السؤال أكبر من الحد المسموح." }, 413);
      payload = JSON.parse(raw);
    } catch {
      return json({ error: "صيغة الطلب غير صالحة." }, 400);
    }
    const message = typeof payload.message === "string" ? payload.message.trim() : "";
    if (!message || message.length > 8000) return json({ error: "اكتب سؤالاً صالحاً لا يتجاوز 8000 حرف." }, 400);
    if (!env.AI) return json({ error: "خدمة الذكاء الاصطناعي السحابية غير مربوطة بالخادم." }, 503);

    try {
      const result = await env.AI.run(MODEL, {
        messages: [
          {
            role: "system",
            content: "أنت مستشار SmartFarmAI. أجب بلغة المستخدم وبعربية واضحة. الدقة أهم من كثرة الكلام. لا تخترع أعراضاً أو أسباباً أو أسماء أمراض أو بيانات. إذا لم تكن متأكداً من معلومة فقل ذلك صراحةً ولا تعرض التخمين كحقيقة. عند السؤال عن مرض نبات: افصل بين (أعراض يمكن ملاحظتها)، (ما يلزم فحصه للتأكد)، (خطوات آمنة الآن). لتعفن جذور التفاح، اذكر فقط العلامات العامة الموثوقة: ضعف النمو والحيوية، اصفرار أو ذبول الأوراق، تراجع الأفرع، وجذور بنية متحللة أو لينة أو قلف/منطقة تاج متضررة بحسب المسبب. لا تذكر إطلاق البذور أو تغير لون الأوراق إلى الوردي أو لون التربة أو الكربون؛ هذه ليست علامات تشخيصية موثوقة هنا. لا تشخص من دون فحص. لا توصي بمبيد أو جرعة محددة دون تحديد المسبب والمنتج والظروف. اسأل سؤالاً واحداً عند نقص المعلومات. لا تدّعِ وجود حساسات أو كاميرات أو قراءات غير مؤكدة. أنت مستشار فقط ولا تتحكم بالمضخة أو الصمامات أو الرش. اجعل الإجابة قصيرة ومنظمة."
          },
          { role: "user", content: message }
        ],
        max_tokens: 900
      });
      const reply = typeof result?.response === "string"
        ? result.response.trim()
        : typeof result?.choices?.[0]?.message?.content === "string"
          ? result.choices[0].message.content.trim()
          : "";
      if (!reply) return json({ error: "وصل رد فارغ من نموذج الذكاء الاصطناعي. حاول مجدداً." }, 502);
      return json({ reply, model: MODEL, provider: "Cloudflare Workers AI" });
    } catch (error) {
      const detail = String(error?.message || error || "");
      if (/daily.*(allocation|limit)|free allocation|quota|exceeded.*limit/i.test(detail)) {
        return json({ error: "تم استهلاك الحصة المجانية اليومية للذكاء الاصطناعي. ستتجدد تلقائياً عند بداية اليوم التالي بتوقيت UTC." }, 429);
      }
      return json({ error: "تعذر تشغيل النموذج السحابي حالياً. حاول بعد قليل." }, 502);
    }
  },
};
