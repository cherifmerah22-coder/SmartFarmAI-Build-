#!/usr/bin/env python3
"""Install cloud-only assistant screens; local chat is intentionally disabled."""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
java_root = root / "SmartFarmAI/app/src/main/java/com/smartfarm/ai"
java_root.mkdir(parents=True, exist_ok=True)

cloud_client = r'''package com.smartfarm.ai

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

object CloudFarmAi {
    private const val ENDPOINT = "https://smartfarmai-cloud-ai.cherifmerah22.workers.dev/v1/chat"

    suspend fun ask(message: String): String = withContext(Dispatchers.IO) {
        val connection = (URL(ENDPOINT).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 20000
            readTimeout = 90000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            setRequestProperty("Accept", "application/json")
        }
        try {
            val payload = JSONObject().put("message", message).toString()
            connection.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val raw = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            val json = try { JSONObject(raw) } catch (_: Exception) {
                throw IOException("استجابة الخادم غير مفهومة (HTTP $status).")
            }
            if (status !in 200..299) {
                throw IOException(json.optString("error").ifBlank { "فشل الخادم (HTTP $status)." })
            }
            json.optString("reply").trim().ifBlank {
                throw IOException("وصل رد فارغ من المساعد السحابي.")
            }
        } finally {
            connection.disconnect()
        }
    }
}
'''
(java_root / "CloudFarmAi.kt").write_text(cloud_client, encoding="utf-8")

screen = r'''@Composable
private fun AiScreen(dao: FarmDao, modifier: Modifier = Modifier) {
    var prompt by remember { mutableStateOf("") }
    var answer by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("المساعد السحابي جاهز عند توفر الإنترنت.") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val trees by dao.observeTrees().collectAsState(initial = emptyList())
    val issues by dao.observeIssues().collectAsState(initial = emptyList())
    val farmContext = "مزرعة 1 هكتار: 544 تفاح، 160 رمان قابسي، 50 زيتون، 6 إجاص؛ 8 صمامات ري يدوية. لا تفترض قياسات أو بث كاميرات غير متاح، ولا تتحكم بالمعدات. السؤال: "
    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("تحليلات ومتابعة المزرعة", style = MaterialTheme.typography.headlineSmall)
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("ملخص المزرعة", style = MaterialTheme.typography.titleMedium)
                Text("الأشجار المسجلة: " + trees.size)
                Text("المشكلات المفتوحة: " + issues.count { it.status == "مفتوحة" })
            }
        }
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("المراقبة والتحليل", style = MaterialTheme.typography.titleMedium)
                Text("تبقى متابعة الطقس وسجلات المزرعة والتنبيهات متاحة. تحليل الكاميرات يتطلب اتصال الكاميرا وتوافق بثها؛ لا نعرض نتيجة تحليل قبل استلام صورة أو بيانات فعلية.")
            }
        }
        Text("المساعد المحلي للدردشة أزيل بناءً على طلبك. التحليل الخلفي وتقارير المزرعة منفصلان عن الدردشة.", style = MaterialTheme.typography.bodyMedium)
        Text("المساعد السحابي", style = MaterialTheme.typography.titleLarge)
        OutlinedTextField(
            value = prompt,
            onValueChange = { prompt = it },
            modifier = Modifier.fillMaxWidth(),
            label = { Text("اسأل المساعد السحابي عن الزراعة أو أي موضوع") },
            minLines = 3
        )
        Button(
            onClick = {
                if (prompt.isNotBlank() && !busy) {
                    val question = farmContext + prompt.trim()
                    busy = true
                    answer = ""
                    status = "جارٍ الاتصال بالمساعد السحابي…"
                    scope.launch {
                        try {
                            answer = CloudFarmAi.ask(question)
                            status = "وصل الرد من المساعد السحابي."
                        } catch (e: Throwable) {
                            status = "تعذر الاتصال: " + (e.message ?: "تحقق من الإنترنت وحاول مجدداً.")
                        } finally {
                            busy = false
                        }
                    }
                }
            },
            enabled = prompt.isNotBlank() && !busy,
            modifier = Modifier.fillMaxWidth()
        ) { Text(if (busy) "جارٍ الاتصال…" else "اسأل المساعد السحابي") }
        Text(status, style = MaterialTheme.typography.bodySmall)
        if (answer.isNotBlank()) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp)) {
                    Text("الإجابة", style = MaterialTheme.typography.titleMedium)
                    Text(answer)
                }
            }
        }
        Text("المساعد يقدم النصائح فقط ولا يتحكم بالمضخة أو الصمامات أو أي معدات.", style = MaterialTheme.typography.bodySmall)
    }
}'''
main = java_root / "MainActivity.kt"
source = main.read_text(encoding="utf-8")
pattern = re.compile(r'@Composable\s+private\s+fun\s+AiScreen\s*\(.*?(?=\n@Composable|\Z)', re.S)
updated, count = pattern.subn(screen, source, count=1)
if count != 1:
    raise SystemExit("Could not safely locate the existing AiScreen composable; refusing to alter the screen.")
main.write_text(updated, encoding="utf-8")
print("Installed cloud-only assistant screen; local chat is disabled.")


# Replace the navigation destination as well: the app opens CloudAiScreen (route 16),
# so it must not retain the legacy local-Qwen fallback generated by older patches.
cloud_screen = r'''@Composable
private fun CloudAiScreen(modifier: Modifier = Modifier) {
    val context = androidx.compose.ui.platform.LocalContext.current
    var prompt by remember { mutableStateOf("") }
    var answer by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("جارٍ فحص المساعد السحابي…") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) {
        status = "المساعد السحابي جاهز عند توفر الإنترنت. الدردشة المحلية غير مفعّلة."
    }
    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text("☁️ المساعد السحابي", style = MaterialTheme.typography.titleLarge)
        Text("يجيب عبر الإنترنت، ويمكنه الاستفادة من آخر سجلات المزرعة اليدوية. لا يدّعي وجود قياسات حساسات غير متصلة.")
        OutlinedTextField(
            value = prompt,
            onValueChange = { prompt = it },
            modifier = Modifier.fillMaxWidth(),
            label = { Text("اكتب سؤالك أو استخدم الإملاء الصوتي في لوحة المفاتيح") },
            minLines = 3
        )
        Button(
            onClick = {
                val question = prompt.trim()
                if (question.isNotEmpty() && !busy) {
                    busy = true
                    answer = ""
                    status = "جارٍ إرسال السؤال إلى المساعد السحابي…"
                    scope.launch {
                        try {
                            val entries = FarmJournal.load(context).take(30).joinToString("\n") { entry ->
                                "- \${entry.category}: \${entry.details} \${entry.value} \${entry.unit}".trim()
                            }
                            val fullPrompt = "أجب بالعربية الواضحة أو الدارجة الجزائرية عند الطلب. لا تخترع قياسات ولا تتحكم بالمعدات.\n\nآخر سجلات المزرعة اليدوية:\n$entries\n\nسؤال المستخدم: $question"
                            answer = CloudFarmAi.ask(fullPrompt)
                            status = "وصل الرد من المساعد السحابي."
                        } catch (e: Exception) {
                            status = "تعذر الحصول على إجابة سحابية: " + (e.message ?: "تحقق من الإنترنت ثم أعد المحاولة.")
                        } finally {
                            busy = false
                        }
                    }
                }
            },
            enabled = prompt.isNotBlank() && !busy,
            modifier = Modifier.fillMaxWidth()
        ) { Text(if (busy) "جارٍ الاتصال…" else "إرسال السؤال") }
        Text(status, style = MaterialTheme.typography.bodySmall)
        if (answer.isNotBlank()) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp)) {
                    Text("الإجابة", style = MaterialTheme.typography.titleMedium)
                    Text(answer)
                }
            }
        }
        Text("المساعد يقدم النصائح والتنبيهات فقط ولا يتحكم بالمضخة أو الصمامات أو المعدات.", style = MaterialTheme.typography.bodySmall)
    }
}'''
cloud_pattern = re.compile(r'@Composable\s+private\s+fun\s+CloudAiScreen\s*\(.*?(?=\n@Composable|\Z)', re.S)
updated_cloud, cloud_count = cloud_pattern.subn(cloud_screen, main.read_text(encoding="utf-8"), count=1)
if cloud_count != 1:
    raise SystemExit("Could not safely replace the active CloudAiScreen navigation destination.")
main.write_text(updated_cloud, encoding="utf-8")
print("Active CloudAiScreen now uses cloud-only chat; no local model fallback remains.")
