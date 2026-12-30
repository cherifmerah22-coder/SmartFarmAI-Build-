import { constantTimeEqual } from "./security.js";

// Best-effort per-isolate throttle; add a Cloudflare edge rate-limit rule for production.
const recentPublicRequests = new Map();
const MODEL = "@cf/google/gemma-4-26b-a4b-it";
const VISION_MODEL = "@cf/meta/llama-3.2-11b-vision-instruct";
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

    // One-time, administrator-only Meta license acknowledgement via Cloudflare's REST API.
    if (url.pathname === "/admin/accept-llama-license") {
      if (request.method !== "POST") return json({ error: "Method not allowed" }, 405);
      if (!env.AGREEMENT_ADMIN_SECRET || !env.CLOUDFLARE_ACCOUNT_ID || !env.CLOUDFLARE_AI_RUN_TOKEN) {
        return json({ error: "يلزم إعداد أسرار الموافقة الإدارية في إعدادات Worker." }, 503);
      }
      const auth = request.headers.get("Authorization") || "";
      const supplied = auth.startsWith("Bearer ") ? auth.slice(7) : "";
      if (!constantTimeEqual(supplied, env.AGREEMENT_ADMIN_SECRET)) {
        return json({ error: "غير مصرح." }, 401);
      }
      try {
        const cfResponse = await fetch(
          `https://api.cloudflare.com/client/v4/accounts/${env.CLOUDFLARE_ACCOUNT_ID}/ai/run/@cf/meta/llama-3.2-11b-vision-instruct`,
          {
            method: "POST",
            headers: {
              "Authorization": `Bearer ${env.CLOUDFLARE_AI_RUN_TOKEN}`,
              "Content-Type": "application/json"
            },
            body: JSON.stringify({ prompt: "agree" })
          }
        );
        const responseText = await cfResponse.text();
        let responseData;
        try { responseData = JSON.parse(responseText); }
        catch { responseData = { raw: responseText.slice(0, 1200) }; }
        return json({
          ok: cfResponse.ok && responseData?.success !== false,
          cloudflare_status: cfResponse.status,
          result: responseData
        }, cfResponse.ok && responseData?.success !== false ? 200 : 502);
      } catch {
        return json({ error: "تعذر الاتصال بواجهة Cloudflare API." }, 502);
      }
    }
    if (request.method !== "POST" || !["/v1/chat", "/v1/vision"].includes(url.pathname)) return json({ error: "Not found" }, 404);

    const ip = request.headers.get("CF-Connecting-IP") || "unknown";
    const now = Date.now();
    const last = recentPublicRequests.get(ip) || 0;
    if (now - last < 2500) return json({ error: "انتظر قليلاً قبل إرسال سؤال آخر." }, 429);
    recentPublicRequests.set(ip, now);
    if (recentPublicRequests.size > 5000) {
      for (const [key, value] of recentPublicRequests) if (now - value > 60000) recentPublicRequests.delete(key);
    }

    const length = Number(request.headers.get("Content-Length") || 0);
    const isVision = url.pathname === "/v1/vision";
    const maxBody = isVision ? 6_000_000 : 12_000;
    if (length > maxBody) return json({ error: "حجم الطلب أكبر من الحد المسموح." }, 413);
    let payload;
    try {
      const raw = await request.text();
      if (raw.length > maxBody) return json({ error: "حجم الطلب أكبر من الحد المسموح." }, 413);
      payload = JSON.parse(raw);
    } catch {
      return json({ error: "صيغة الطلب غير صالحة." }, 400);
    }
    if (isVision) {
      const image = typeof payload.image === "string" ? payload.image : "";
      const prompt = typeof payload.prompt === "string" ? payload.prompt.trim() : "";
      if (!image || image.length > 5_600_000 || !/^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/=]+$/.test(image)) {
        return json({ error: "الصورة غير صالحة أو أكبر من الحد المسموح (4 MB تقريباً). أرسل JPEG أو PNG أو WebP." }, 400);
      }
      if (prompt.length > 1200) return json({ error: "وصف المهمة أطول من الحد المسموح." }, 400);
      if (!env.AI) return json({ error: "خدمة تحليل الصور السحابية غير مربوطة بالخادم." }, 503);
      try {
        // Meta requires a one-time license acknowledgement through the model API.
        // Send the exact acknowledgement as the model's prompt field before inference.
        await env.AI.run(VISION_MODEL, { prompt: "agree" });

        // Workers AI's Llama Vision API accepts the image as a top-level
        // data URI alongside text-only chat messages (not OpenAI image_url parts).
        const result = await env.AI.run(VISION_MODEL, {
          messages: [
            { role: "system", content: "أنت محلل صور زراعية ومراقبة لمزرعة SmartFarmAI. حلل فقط ما يظهر بوضوح في الصورة. لا تخترع أعراضاً أو تفاصيل ولا تعتبر الصورة وحدها تشخيصاً مؤكداً. اذكر: نوع المشهد والمنطقة إن أمكن، الملاحظات المرئية، المشكلة المحتملة، درجة الثقة (منخفضة/متوسطة/مرتفعة مع سببها)، ما لا يمكن تأكيده من الصورة، خطوات تحقق آمنة، والحل أو الإجراء المقترح. إذا لم تظهر مشكلة فقل لا توجد مشكلة واضحة في هذه الصورة ولا تدّعِ أن كل شيء سليم. للأشجار لا تحدد مرضاً أو مبيداً أو جرعة دون فحص. للخزان قدّر المستوى بصرياً فقط إذا ظهرت حدوده بوضوح. للدجاج والكلاب صف السلوك المرئي ولا تقدم تشخيصاً طبياً. للأمن صف الحركة الظاهرة دون محاولة تحديد الهوية. لا تصدر أوامر تشغيل مضخة أو صمامات أو رش. أجب بالعربية." },
            { role: "user", content: prompt || "حلل صورة كاميرا المزرعة واكتشف المشكلات الظاهرة واقترح خطوات التحقق والحل." }
          ],
          image,
          max_tokens: 1000
        });
        const reply = typeof result?.response === "string" ? result.response.trim()
          : typeof result?.result === "string" ? result.result.trim()
          : typeof result?.choices?.[0]?.message?.content === "string" ? result.choices[0].message.content.trim() : "";
        if (!reply) return json({ error: "لم يرجع نموذج الرؤية نتيجة صالحة." }, 502);
        return json({ reply, model: VISION_MODEL, provider: "Cloudflare Workers AI Vision" });
      } catch (error) {
        const detail = String(error?.message || error || "");
        if (/agree|license|acceptable use/i.test(detail)) return json({ error: "يلزم قبول ترخيص Meta لنموذج الرؤية مرة واحدة في حساب Cloudflare قبل أول تحليل." }, 503);
        if (/daily.*(allocation|limit)|free allocation|quota|exceeded.*limit/i.test(detail)) return json({ error: "تم استهلاك حصة الذكاء الاصطناعي المتاحة حالياً." }, 429);
        return json({ error: "تعذر تحليل الصورة حالياً. تحقق من تفعيل نموذج الرؤية في Cloudflare ثم أعد المحاولة." }, 502);
      }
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
        max_tokens: 900,
        chat_template_kwargs: { enable_thinking: false }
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
