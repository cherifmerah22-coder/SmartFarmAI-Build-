#!/usr/bin/env python3
from pathlib import Path

root = Path("SmartFarmAI/app/src/main")
cpp = root / "cpp/native-lib.cpp"
source = cpp.read_text(encoding="utf-8")

source = source.replace("p.n_ctx=2048; p.n_batch=512; p.n_threads=4; p.n_threads_batch=4;", "p.n_ctx=512; p.n_batch=64; p.n_ubatch=64; p.n_threads=4; p.n_threads_batch=4;")
old = """    auto batch=llama_batch_init(n,0,1); batch.n_tokens=n;
    for(int i=0;i<n;i++){batch.token[i]=tokens[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=(i==n-1);}
    if(llama_decode(context,batch)!=0){llama_batch_free(batch);return env->NewStringUTF("تعذر تشغيل النموذج؛ قد تكون الذاكرة غير كافية.");}
    llama_batch_free(batch);
"""
new = """    if(n > 600) return env->NewStringUTF("السؤال وسياق البيانات أطول من سعة النموذج. اختصر السؤال أو أرسل بيانات أقل.");
    // Smaller context and batches reduce peak RAM pressure on mid-range Android phones.
    // llama_decode must not receive more tokens than the configured n_batch.
    // Feed the prompt in bounded chunks, keeping logits only for its final token.
    for(int start=0; start<n; start+=64) {
        int count=std::min(64,n-start);
        __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER prompt_chunk_start=%d count=%d",start,count);
        auto batch=llama_batch_init(count,0,1); batch.n_tokens=count;
        for(int j=0;j<count;j++) {
            int i=start+j;
            batch.token[j]=tokens[i]; batch.pos[j]=i;
            batch.n_seq_id[j]=1; batch.seq_id[j][0]=0;
            batch.logits[j]=(i==n-1);
        }
        int decode_status=llama_decode(context,batch);
        llama_batch_free(batch);
        if(decode_status!=0) return env->NewStringUTF("فشل تحليل السؤال داخل النموذج المحلي. أعد المحاولة بسؤال أقصر.");
    }
    __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER prompt_decode_done");
"""
if old not in source:
    raise SystemExit("Expected local prompt decode block not found; refusing unsafe patch")
if "llama_decode must not receive more tokens than the configured n_batch" not in source:
    source = source.replace(old,new,1)
if "#include <algorithm>" not in source:
    source = source.replace("#include <jni.h>", "#include <jni.h>\n#include <algorithm>",1)
# Keep the on-device system prompt short to reduce CPU prefill work.
import re
source, prompt_count = re.subn(
    r'std::string prompt=".*?";',
    lambda _: 'std::string prompt="<|im_start|>system\\nAnswer accurately and briefly. For farm questions, give cautious advice; never invent measurements or control equipment.\\n<|im_end|>\\n<|im_start|>user\\n";',
    source, count=1, flags=re.S
)
if prompt_count != 1:
    raise SystemExit("Could not uniquely replace the local AI prompt")
cpp.write_text(source,encoding="utf-8")

old_loop = """        llama_token t=llama_sampler_sample(sampler,context,-1); if(llama_vocab_is_eog(vocab,t)) break;
        int count=llama_token_to_piece(vocab,t,piece.data(),(int)piece.size(),0,true); if(count>0)out.append(piece.data(),count);
        auto b=llama_batch_init(1,0,1); b.n_tokens=1;b.token[0]=t;b.pos[0]=pos++;b.n_seq_id[0]=1;b.seq_id[0][0]=0;b.logits[0]=true;
        if(llama_decode(context,b)!=0){llama_batch_free(b);break;} llama_batch_free(b);
"""
new_loop = """        llama_token t=llama_sampler_sample(sampler,context,-1);
        if(llama_vocab_is_eog(vocab,t)) break;
        // Advance the sampler state after every selected token.
        llama_sampler_accept(sampler,t);
        int count=llama_token_to_piece(vocab,t,piece.data(),(int)piece.size(),0,true);
        if(count>0) out.append(piece.data(),count);
        auto b=llama_batch_init(1,0,1);
        b.n_tokens=1; b.token[0]=t; b.pos[0]=pos++;
        b.n_seq_id[0]=1; b.seq_id[0][0]=0; b.logits[0]=true;
        int generation_status=llama_decode(context,b);
        llama_batch_free(b);
        if(generation_status!=0) {
            if(out.empty()) out="تعذر إكمال التوليد؛ ذاكرة الهاتف غير كافية.";
            break;
        }
"""
if old_loop in source and "llama_sampler_accept(sampler,t)" not in source:
    source=source.replace(old_loop,new_loop,1)

local = root / "java/com/smartfarm/ai/LocalFarmAi.kt"
k = local.read_text(encoding="utf-8")
old_ask = 'try{nativeGenerate(text,24)}catch(e:Throwable){"تعذر التحليل: "+(e.message?:"خطأ غير معروف")}'
new_ask = 'try{nativeGenerate(text,512).ifBlank{"لم يُنتج النموذج المحلي إجابة. جرّب سؤالاً أقصر."}}catch(e:Throwable){"تعذر التحليل: "+(e.message?:"خطأ غير معروف")}'
if old_ask in k:
    k = k.replace(old_ask,new_ask,1)
k = k.replace("nativeGenerate(text,512)", "nativeGenerate(text,64)")
k = k.replace("nativeGenerate(text,192)", "nativeGenerate(text,96)")
local.write_text(k,encoding="utf-8")

main = root / "java/com/smartfarm/ai/MainActivity.kt"
m = main.read_text(encoding="utf-8")
m = m.replace(
    'status=if(cloudReady)"المساعد السحابي متصل. لا حاجة لإدخال رابط أو مفتاح." else "السحابي غير متاح حالياً؛ سيُستخدم المساعد المحلي عند إرسال السؤال."',
    'status=if(cloudReady)"الخادم قابل للوصول ومفتاح الخدمة مضبوط؛ لم يُختبر توليد الإجابة بعد. الاختبار الحقيقي يتم عند إرسال سؤال." else "الخادم غير متاح حالياً؛ سيُستخدم المساعد المحلي عند إرسال السؤال."'
)
m = m.replace(
    'status=if(cloudReady)"تم الاتصال بالخادم." else "تعذر الاتصال؛ ستُجرّب الإجابة المحلية."',
    'status=if(cloudReady)"الخادم يستجيب لفحص الحالة فقط؛ أرسل سؤالاً لاختبار خدمة الإجابة." else "تعذر الوصول إلى الخادم؛ ستُجرّب الإجابة المحلية."'
)
m = m.replace(
    'catch(_:Exception) {\n      status="تعذر الاتصال بالسحابة؛ جارٍ تجهيز Qwen المحلي…"',
    'catch(cloudError:Exception) {\n      status="فشل طلب المحادثة السحابية: "+(cloudError.message?:"خطأ غير معروف")+" — جارٍ تجهيز Qwen المحلي…"'
)
m = m.replace(
    'if(localReady){answer=LocalFarmAi.ask(prompt);status="أُجيب عن سؤالك محلياً دون إنترنت."}',
    'if(localReady){answer=LocalFarmAi.ask(prompt);status="أُجيب عن سؤالك محلياً دون إنترنت. (السحابي لم يُكمل طلب المحادثة.)"}'
)
main.write_text(m,encoding="utf-8")
print("AI runtime safeguards and truthful cloud/chat status applied.")
