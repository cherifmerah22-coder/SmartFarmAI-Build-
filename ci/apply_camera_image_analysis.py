#!/usr/bin/env python3
from pathlib import Path
main=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/MainActivity.kt")
client=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/CloudAiClient.kt")
s=main.read_text(encoding="utf-8")
c=client.read_text(encoding="utf-8")
def add_import(source, line):
    if line not in source:
        source=source.replace("package com.smartfarm.ai", "package com.smartfarm.ai\n"+line, 1)
    return source
for imp in (
    "import androidx.activity.compose.rememberLauncherForActivityResult",
    "import androidx.activity.result.contract.ActivityResultContracts",
    "import kotlinx.coroutines.Dispatchers",
    "import kotlinx.coroutines.launch",
    "import kotlinx.coroutines.withContext",
    "import android.graphics.Bitmap",
    "import android.graphics.BitmapFactory",
    "import android.util.Base64",
    "import java.io.ByteArrayOutputStream",
):
    s=add_import(s,imp)
# Add the image request API to the existing cloud client.
method='''
 suspend fun analyzeImage(dataUri:String,prompt:String):String=withContext(Dispatchers.IO){
  require(dataUri.startsWith("data:image/jpeg;base64,") || dataUri.startsWith("data:image/png;base64,") || dataUri.startsWith("data:image/webp;base64,")) { "صيغة الصورة غير مدعومة." }
  val raw=request(BASE_URL+"/v1/vision",JSONObject().put("image",dataUri).put("prompt",prompt).toString())
  JSONObject(raw).optString("reply").ifBlank{throw IllegalStateException("لم يرجع نموذج تحليل الصور إجابة صالحة.")}
 }
'''
if "suspend fun analyzeImage(" not in c:
    anchor=" suspend fun ask(message:String):String=withContext(Dispatchers.IO){"
    if anchor not in c: raise SystemExit("CloudAiClient ask method missing")
    c=c.replace(anchor,method+"\n"+anchor,1)
# Replace the informational camera stub with a real saved-snapshot analysis screen.
start=s.find("@Composable\nprivate fun CameraModuleScreen(")
if start<0: raise SystemExit("CameraModuleScreen not found")
end=s.find("\n@Composable\nprivate fun ModernFarmDashboard(",start)
if end<0: raise SystemExit("Camera dashboard boundary not found")
screen=r'''
@Composable
private fun CameraModuleScreen(modifier: Modifier = Modifier) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    var busy by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("اختر صورة محفوظة من تطبيق Citonics Pro أو Visidom لتحليلها.") }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            busy = true
            result = ""
            status = "جارٍ تجهيز الصورة وإرسالها للتحليل…"
            scope.launch {
                try {
                    val dataUri = withContext(Dispatchers.IO) {
                        val source = context.contentResolver.openInputStream(uri)
                            ?: throw IllegalStateException("تعذر فتح الصورة المختارة.")
                        val bitmap = source.use { BitmapFactory.decodeStream(it) }
                            ?: throw IllegalStateException("ملف الصورة غير صالح.")
                        val maxSide = maxOf(bitmap.width, bitmap.height)
                        val scaled = if (maxSide > 1600) {
                            val ratio = 1600f / maxSide
                            Bitmap.createScaledBitmap(bitmap, (bitmap.width * ratio).toInt().coerceAtLeast(1),
                                (bitmap.height * ratio).toInt().coerceAtLeast(1), true)
                        } else bitmap
                        val output = ByteArrayOutputStream()
                        if (!scaled.compress(Bitmap.CompressFormat.JPEG, 82, output))
                            throw IllegalStateException("تعذر ضغط الصورة.")
                        if (output.size() > 4 * 1024 * 1024)
                            throw IllegalStateException("الصورة أكبر من 4 MB بعد الضغط.")
                        "data:image/jpeg;base64," + Base64.encodeToString(output.toByteArray(), Base64.NO_WRAP)
                    }
                    result = CloudAiClient.analyzeImage(dataUri,
                        "هذه صورة من كاميرا مزرعة. حدد المشكلات الظاهرة والحل وخطوات التحقق ودرجة الثقة، ولا تخمن.")
                    status = "اكتمل تحليل الصورة."
                } catch (e: Exception) {
                    status = "تعذر التحليل: " + (e.message ?: "خطأ غير معروف")
                } finally { busy = false }
            }
        }
    }
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("تحليل صور الكاميرات", style = MaterialTheme.typography.headlineSmall)
        Text("اختر لقطة محفوظة من Citonics Pro أو Visidom. سيرصد الذكاء الاصطناعي العلامات الظاهرة ويقترح المشكلة المحتملة وخطوات التحقق والحل.")
        Button(onClick = { picker.launch("image/*") }, enabled = !busy, modifier = Modifier.fillMaxWidth()) {
            Text(if (busy) "جارٍ تحليل الصورة…" else "اختيار صورة كاميرا وتحليلها")
        }
        OutlinedButton(onClick = {
            context.startActivity(android.content.Intent(context, CameraConfigActivity::class.java))
        }, modifier = Modifier.fillMaxWidth()) { Text("إضافة أو إعداد كاميرا") }
        Text(status, style = MaterialTheme.typography.bodySmall)
        if (busy) CircularProgressIndicator()
        if (result.isNotBlank()) Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("نتيجة التحليل", style = MaterialTheme.typography.titleLarge)
                Text(result)
            }
        }
        Text("مهم: هذه النسخة تحلل صورة تختارها يدوياً، ولا تسحب البث المباشر أو الصور تلقائياً من الكاميرا بعد. يلزم تفعيل نموذج الرؤية وقبول ترخيصه في Cloudflare. لا تستخدم النتيجة وحدها لتشخيص مرض أو تحديد مبيد.", style = MaterialTheme.typography.bodySmall)
    }
}
'''
s=s[:start]+screen+s[end:]
main.write_text(s,encoding="utf-8")
client.write_text(c,encoding="utf-8")
print("Camera saved-image analysis screen and cloud client added.")
