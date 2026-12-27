#!/usr/bin/env python3
"""Install the authenticated offline-first sync client and account-screen action."""
from pathlib import Path

root = Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai")
engine = root / "FarmSyncEngine.kt"
account = root / "AccountAuth.kt"
template = Path("ci/templates/FarmSyncEngine.kt")
if not template.is_file():
    raise SystemExit("Missing FarmSyncEngine template")
engine.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
s = account.read_text(encoding="utf-8")
if "FarmSyncEngine.sync(" not in s:
    s = s.replace("import kotlinx.coroutines.withContext", "import kotlinx.coroutines.withContext\nimport androidx.compose.runtime.LaunchedEffect\nimport com.smartfarm.ai.data.FarmDatabase", 1)
    s = s.replace("    var refreshFailed by remember{mutableStateOf(false)}", "    var refreshFailed by remember{mutableStateOf(false)}\n    var syncBusy by remember{mutableStateOf(false)}", 1)
    marker = "    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),"
    action = """    fun runFarmSync() {
        val current = session ?: return
        if (syncBusy) return
        syncBusy = true
        status = "جارٍ مزامنة سجلات المزرعة بأمان…"
        scope.launch {
            try {
                val (renewed, result) = FarmSyncEngine.sync(context, FarmDatabase.get(context), current)
                if (renewed.accessToken != current.accessToken) {
                    SecureSessionStore.save(context, renewed)
                    session = renewed
                }
                status = "اكتملت المزامنة. أُرسل " + result.pushed + " تغييراً واستُقبل " + result.pulled + " تغييراً. المتبقي محلياً: " + result.pending + "."
            } catch (ex: Exception) {
                status = "تعذرت المزامنة الآن؛ بياناتك المحلية محفوظة. " + (ex.message ?: "تحقق من الاتصال وإعداد الخادم.")
            } finally { syncBusy = false }
        }
    }
    LaunchedEffect(session?.accessToken) {
        if (session != null && SupabaseEmailAuth.configured) runFarmSync()
    }
"""
    if marker not in s:
        raise SystemExit("Could not locate AccountScreen layout insertion point")
    s = s.replace(marker, action + marker, 1)
    old = """            Text(status,style=MaterialTheme.typography.bodyMedium)
            Button(enabled=!busy,onClick={"""
    new = """            Text(status,style=MaterialTheme.typography.bodyMedium)
            Button(enabled=!syncBusy,onClick={runFarmSync()},modifier=Modifier.fillMaxWidth()) {
                Text(if(syncBusy) "جارٍ المزامنة…" else "مزامنة بيانات المزرعة الآن")
            }
            Text("تُحفظ التغييرات دون إنترنت؛ افتح هذه الشاشة أو اضغط المزامنة بعد عودة الاتصال.",style=MaterialTheme.typography.bodySmall)
            Button(enabled=!busy,onClick={"""
    if old not in s:
        raise SystemExit("Could not locate signed-in account action area")
    s = s.replace(old, new, 1)
    s = s.replace("مزامنة بيانات المزرعة بين الأجهزة لم تُفعّل بعد", "تُتاح مزامنة بيانات المزرعة بعد تسجيل الدخول وإعداد الخادم", 1)
    s = s.replace("بيانات المزرعة تبقى محفوظة محلياً. مزامنة الأجهزة تتطلب إعداد خادم الحسابات وربط قاعدة البيانات.",
                  "بيانات المزرعة محفوظة محلياً. بعد تسجيل الدخول تُزامن السجلات المدعومة بين الأجهزة عند الاتصال.", 1)
    account.write_text(s, encoding="utf-8")

if not engine.is_file() or "fun sync(context: Context" not in engine.read_text(encoding="utf-8"):
    raise SystemExit("Farm sync engine was not installed")
a = account.read_text(encoding="utf-8")
for required in ("FarmSyncEngine.sync(", "مزامنة بيانات المزرعة الآن", "FarmDatabase.get(context)",
                 "تعذرت المزامنة الآن", "بياناتك المحلية محفوظة"):
    if required not in a:
        raise SystemExit("Account sync UI missing: " + required)
print("Authenticated offline-first farm sync engine and account-screen sync action installed.")
