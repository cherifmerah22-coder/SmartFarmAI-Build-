#!/usr/bin/env python3
from pathlib import Path
main=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/MainActivity.kt")
s=main.read_text(encoding="utf-8")
def rep(old,new,label):
 global s
 if old in s:s=s.replace(old,new,1)
 elif new not in s:raise SystemExit("Missing camera patch target: "+label)
rep('    val reachable: Boolean\n)','    val reachable: Boolean,\n    val streamVerified: Boolean = false\n)','camera model')
rep('o.optString("username"), o.optString("password"), o.optBoolean("reachable")\n                ))','o.optString("username"), o.optString("password"), o.optBoolean("reachable"), o.optBoolean("streamVerified", false)\n                ))','camera restore')
rep('.put("password", cam.password).put("reachable", cam.reachable))','.put("password", cam.password).put("reachable", cam.reachable).put("streamVerified", cam.streamVerified))','camera persistence')
rep('Text("تم اختبار الوصول الشبكي فقط؛ لم يتم تأكيد بث الفيديو.", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodySmall)',
'''Text(if (cam.streamVerified) "تم تأكيد بث RTSP في آخر اختبار." else "غير مفعّلة: لم يتم تأكيد بث الفيديو.", color = if (cam.streamVerified) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)''','camera status')
rep('RtspCameraPreview(cam, onClose = { previewCamera = null })',
'''RtspCameraPreview(cam, onClose = { previewCamera = null },
                onVerified = {
                    val index = cameras.indexOfFirst { it.id == cam.id }
                    if (index >= 0) { cameras[index] = cameras[index].copy(reachable = true, streamVerified = true); persist() }
                },
                onFailed = {
                    val index = cameras.indexOfFirst { it.id == cam.id }
                    if (index >= 0) { cameras[index] = cameras[index].copy(reachable = false, streamVerified = false); persist() }
                    message = "فشل اختبار البث: " + it
                })''','preview call')
# Expose the separately implemented encrypted enrollment form from the home dashboard.
launcher = '    val context = androidx.compose.ui.platform.LocalContext.current\n'
if 'CameraConfigActivity::class.java' not in s:
    dashboard_anchor = """private fun ModernFarmDashboard(
    dao: FarmDao,
    onNavigate: (Int) -> Unit,
    modifier: Modifier = Modifier
) {"""
    if dashboard_anchor not in s:
        raise SystemExit("Dashboard entry point missing; refusing to add an unreachable camera form")
    s = s.replace(dashboard_anchor, dashboard_anchor + '\n' + launcher, 1)
    button_anchor = '        Text("البيانات غير المقاسة لا تُعرض كأنها قياسات فعلية.",'
    button = '''        androidx.compose.material3.Button(
            onClick = { context.startActivity(android.content.Intent(context, CameraConfigActivity::class.java)) },
            modifier = Modifier.fillMaxWidth()
        ) { Text("إضافة كاميرا / إعداد اتصال جديد") }
'''
    if button_anchor not in s:
        raise SystemExit("Dashboard footer anchor missing; refusing an unsafe blind edit")
    s = s.replace(button_anchor, button + button_anchor, 1)

rep('private fun RtspCameraPreview(camera: FarmCameraEntry, onClose: () -> Unit) {',
'''private fun RtspCameraPreview(camera: FarmCameraEntry, onClose: () -> Unit,
    onVerified: () -> Unit, onFailed: (String) -> Unit) {
    var streamStatus by remember(camera.id) { mutableStateOf("جارٍ محاولة فتح بث RTSP…") }''','preview signature')
rep('androidx.compose.runtime.DisposableEffect(player) { onDispose { player.release() } }',
'''androidx.compose.runtime.DisposableEffect(player) {
        val listener = object : androidx.media3.common.Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == androidx.media3.common.Player.STATE_READY) {
                    streamStatus = "نجح تشغيل بث RTSP."
                    onVerified()
                } else if (playbackState == androidx.media3.common.Player.STATE_BUFFERING) {
                    streamStatus = "جارٍ تحميل بث الكاميرا…"
                }
            }
            override fun onPlayerError(error: androidx.media3.common.PlaybackException) {
                streamStatus = "فشل البث: " + (error.message ?: "خطأ غير محدد")
                onFailed(error.message ?: "تعذر فتح بث RTSP")
            }
        }
        player.addListener(listener)
        onDispose { player.removeListener(listener); player.release() }
    }''','player listener')
main.write_text(s,encoding="utf-8")

# Cloud assistant and camera previews require network access.
manifest = Path("SmartFarmAI/app/src/main/AndroidManifest.xml")
m = manifest.read_text(encoding="utf-8")
for permission in ("android.permission.INTERNET", "android.permission.ACCESS_NETWORK_STATE"):
    if permission not in m:
        m = m.replace("<application", '<uses-permission android:name="' + permission + '" />\n    <application', 1)
manifest.write_text(m, encoding="utf-8")

# Keep RTSP playback and scheduled-report dependencies without bringing back llama.cpp.
gradle = Path("SmartFarmAI/app/build.gradle.kts")
g = gradle.read_text(encoding="utf-8")
for dependency in (
    "androidx.media3:media3-exoplayer:1.5.1",
    "androidx.media3:media3-common:1.5.1",
    "androidx.media3:media3-exoplayer-rtsp:1.5.1",
    "androidx.media3:media3-ui:1.5.1",
    "androidx.work:work-runtime-ktx:2.10.0",
):
    if dependency not in g:
        g = g.replace("dependencies {", 'dependencies {\n    implementation("' + dependency + '")', 1)
gradle.write_text(g, encoding="utf-8")

print("RTSP playback callbacks and required Media3/WorkManager dependencies added.")
