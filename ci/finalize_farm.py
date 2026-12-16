#!/usr/bin/env python3
from pathlib import Path
import re

root = Path("SmartFarmAI")
app = root / "app"

# Lock farm weather to the user's exact farm coordinates. Never geocode a town
# or use the phone's location for this farm.
weather = """package com.smartfarm.ai
import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class FarmForecastDay(
    val date: String, val high: Double, val low: Double,
    val rain: Double, val rainProbability: Int, val windMax: Double
)

data class FarmWeather(
    val place: String, val temp: Double, val humidity: Int, val wind: Double,
    val rain: Double, val high: Double, val low: Double, val updated: Long,
    val cached: Boolean, val forecast: List<FarmForecastDay>
)

object WeatherService {
    const val FARM_LATITUDE = 35.798002
    const val FARM_LONGITUDE = 5.912294
    private const val PREFS = "weather_cache"

    fun load(context: Context): FarmWeather = try {
        val endpoint = String.format(
            java.util.Locale.US,
            "https://api.open-meteo.com/v1/forecast?latitude=%.6f&longitude=%.6f&current=temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max&forecast_days=7&timezone=auto",
            FARM_LATITUDE, FARM_LONGITUDE
        )
        val data = request(endpoint)
        val current = data.getJSONObject("current")
        val daily = data.getJSONObject("daily")
        val now = System.currentTimeMillis()
        val result = FarmWeather(
            "مزرعة جميلة وذكية",
            current.getDouble("temperature_2m"),
            current.getInt("relative_humidity_2m"),
            current.getDouble("wind_speed_10m"),
            current.getDouble("precipitation"),
            daily.getJSONArray("temperature_2m_max").getDouble(0),
            daily.getJSONArray("temperature_2m_min").getDouble(0),
            now, false, buildForecast(daily)
        )
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putString("json", data.toString())
            .putString("place", result.place)
            .putLong("updated", now)
            .apply()
        result
    } catch (error: Exception) {
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val raw = prefs.getString("json", null) ?: throw error
        val data = JSONObject(raw)
        val current = data.getJSONObject("current")
        val daily = data.getJSONObject("daily")
        FarmWeather(
            prefs.getString("place", "مزرعة جميلة وذكية")!!,
            current.getDouble("temperature_2m"),
            current.getInt("relative_humidity_2m"),
            current.getDouble("wind_speed_10m"),
            current.getDouble("precipitation"),
            daily.getJSONArray("temperature_2m_max").getDouble(0),
            daily.getJSONArray("temperature_2m_min").getDouble(0),
            prefs.getLong("updated", 0L), true, buildForecast(daily)
        )
    }

    private fun buildForecast(daily: JSONObject): List<FarmForecastDay> {
        val dates = daily.getJSONArray("time")
        val highs = daily.getJSONArray("temperature_2m_max")
        val lows = daily.getJSONArray("temperature_2m_min")
        val rains = daily.getJSONArray("precipitation_sum")
        val probabilities = daily.getJSONArray("precipitation_probability_max")
        val winds = daily.getJSONArray("wind_speed_10m_max")
        return (0 until dates.length()).map { index ->
            FarmForecastDay(
                dates.getString(index), highs.getDouble(index), lows.getDouble(index),
                rains.getDouble(index), probabilities.optInt(index, 0), winds.getDouble(index)
            )
        }
    }

    private fun request(address: String): JSONObject {
        val connection = URL(address).openConnection() as HttpURLConnection
        connection.connectTimeout = 12000
        connection.readTimeout = 15000
        return try {
            if (connection.responseCode !in 200..299)
                throw IllegalStateException("خدمة الطقس غير متاحة: HTTP ${connection.responseCode}")
            JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
        } finally {
            connection.disconnect()
        }
    }
}
"""
weather_path = app / "src/main/java/com/smartfarm/ai/WeatherService.kt"
weather_path.parent.mkdir(parents=True, exist_ok=True)
weather_path.write_text(weather)

# Keep the version explicit and monotonic for this corrected package.
gradle = app / "build.gradle.kts"
g = gradle.read_text()
g = re.sub(r'versionCode\s*=\s*\d+', 'versionCode = 10', g)
g = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "0.6.1"', g)
gradle.write_text(g)

# Replace emoji-only navigation markers with a consistent compact symbol set.
main = app / "src/main/java/com/smartfarm/ai/MainActivity.kt"
if main.exists():
    m = main.read_text()
    old = 'listOf("⌂","🌳","⚠","💧","🥚","🚰","⚡","🐕","💰","📦","📷","✓","🧠","☀","📊","📹")[index]'
    new = 'listOf("⌂","♧","⚠","◉","◍","▤","ϟ","⌁","◈","▦","✎","✓","✧","☼","▥","▣")[index]'
    m = m.replace(old, new)
    main.write_text(m)

# Make it explicit in the UI that the current camera test checks network reachability,
# not a verified RTSP video stream. This prevents a false compatibility claim.
for source in app.rglob("*.kt"):
    t = source.read_text()
    t = t.replace(
        "هذا لا يؤكد توافق بث الفيديو.",
        "هذا اختبار وصول الشبكة فقط، ولا يؤكد توافق بث الفيديو أو RTSP."
    )
    source.write_text(t)


# Weather adaptation guidance for the actual farm assets: orchard species,
# poultry and dogs. These are conservative prompts, not veterinary diagnosis
# or automated irrigation/actuation commands.
advisor = """package com.smartfarm.ai

data class WeatherAdvice(val subject: String, val level: String, val title: String, val details: String)

object FarmWeatherAdvisor {
    fun evaluate(w: FarmWeather): List<WeatherAdvice> {
        val out = mutableListOf<WeatherAdvice>()
        fun add(s: String, l: String, t: String, d: String) { out += WeatherAdvice(s, l, t, d) }

        if (w.low <= 0.0) {
            add("التفاح Golden وGala Star", "خطر", "احتمال الصقيع", "تحقق من مرحلة الإزهار أو العقد؛ احمِ الأجزاء الحساسة وفق إرشاد زراعي محلي. لا تشغّل الري آلياً.")
            add("الرمان القابسي", "تنبيه", "برودة وصقيع محتمل", "راقب الأشجار الصغيرة والنموات الحديثة وتحقق من رطوبة التربة.")
            add("الزيتون أربكينا", "تنبيه", "انخفاض الحرارة", "راقب الأشجار الفتية والرياح الباردة، وتجنب التقليم أثناء موجة البرد.")
            add("الإجاص", "خطر", "احتمال الصقيع", "تحقق من مرحلة البراعم والإزهار؛ الأزهار والثمار الحديثة أكثر حساسية.")
        }
        if (w.high >= 35.0 || w.temp >= 35.0)
            add("جميع الأشجار", "خطر", "حرارة مرتفعة", "افحص الذبول ورطوبة منطقة الجذور؛ اضبط السقي يدوياً حسب التربة واحتياج الصنف.")
        if (w.wind >= 40.0)
            add("جميع الأشجار", "تنبيه", "رياح قوية", "افحص الأفرع والدعامات والسياج بعد هدوء الرياح وأبعد الأجسام المتطايرة.")
        if (w.rain >= 10.0 || w.humidity >= 85)
            add("التفاح والرمان والإجاص", "مراقبة", "رطوبة مرتفعة", "راقب علامات الأمراض الفطرية على الأوراق والثمار وتجنب تبليل المجموع الخضري دون حاجة.")

        if (w.temp >= 30.0 || w.high >= 32.0)
            add("الدجاج", "خطر", "إجهاد حراري محتمل", "وفر ماءً نظيفاً وظلاً وتهوية آمنة؛ راقب اللهاث والخمول واستشر البيطري عند ظهور أعراض.")
        else if (w.temp <= 5.0 || w.low <= 2.0)
            add("الدجاج", "تنبيه", "برد محتمل", "حافظ على فرشة جافة وامنع تيارات الهواء وتسرب المطر مع إبقاء تهوية كافية.")
        if (w.humidity >= 80 || w.rain > 0.0 || w.wind >= 35.0)
            add("الدجاج", "مراقبة", "رطوبة أو عاصفة", "افحص سقف الحظيرة والفرشة وثبّت المداخل؛ لا تغلق التهوية بالكامل.")

        if (w.temp >= 30.0 || w.high >= 33.0)
            add("الكلاب", "خطر", "حرارة مرتفعة", "وفر الظل والماء ومأوى جيد التهوية وتجنب المشي وقت الحر؛ اللهاث الشديد أو الترنح يستدعي بيطرياً عاجلاً.")
        else if (w.temp <= 5.0 || w.low <= 2.0)
            add("الكلاب", "تنبيه", "برد شديد", "وفر مأوى جافاً محمياً من الرياح وماءً غير متجمد وراقب الارتجاف والخمول.")
        if (w.rain > 0.0 || w.wind >= 40.0)
            add("الكلاب", "مراقبة", "مطر أو رياح", "تأكد من مأوى جاف وآمن وثبّت الأشياء التي قد تتطاير.")

        if (out.isEmpty())
            add("المزرعة كاملة", "مطمئن", "لا توجد إشارة طقس حرجة حالياً", "استمر في المراقبة؛ الطقس وحده لا يحدد احتياج السقي أو صحة النبات والحيوان.")
        return out
    }
}
"""
advisor_path = app / "src/main/java/com/smartfarm/ai/FarmWeatherAdvisor.kt"
advisor_path.parent.mkdir(parents=True, exist_ok=True)
advisor_path.write_text(advisor)

print("Final farm configuration applied: fixed coordinates, v0.6.1, refreshed navigation symbols.")


# Manual camera enrollment: encrypted credentials, explicit network test, no false stream-success claim.
camera = app / "src/main/java/com/smartfarm/ai/CameraConfigActivity.kt"
camera.write_text(r"""package com.smartfarm.ai

import android.app.Activity
import android.os.Bundle
import android.view.ViewGroup
import android.widget.*
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import org.json.JSONArray
import org.json.JSONObject
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executors

class CameraConfigActivity : Activity() {
    private val io = Executors.newSingleThreadExecutor()
    private lateinit var name: EditText
    private lateinit var zone: EditText
    private lateinit var model: EditText
    private lateinit var protocol: Spinner
    private lateinit var host: EditText
    private lateinit var port: EditText
    private lateinit var username: EditText
    private lateinit var password: EditText
    private lateinit var status: TextView
    // A successful TCP check is required before saving and is bound to the exact host/port tested.
    private var lastTestSucceeded = false
    private var lastTestHost: String? = null
    private var lastTestPort: Int? = null
    private val protocols = listOf("RTSP", "ONVIF", "HTTP/HTTPS", "P2P / Cloud", "غير معروف")

    private fun securePrefs() = EncryptedSharedPreferences.create(
        this, "camera_credentials",
        MasterKey.Builder(this).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build(),
        EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
        EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 24, 32, 32)
        }
        fun field(label: String, hintText: String = ""): EditText {
            root.addView(TextView(this).apply { text = label; textSize = 14f })
            return EditText(this).apply {
                hint = hintText
                setSingleLine(true)
                root.addView(this, LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT))
            }
        }
        root.addView(TextView(this).apply { text = "إضافة كاميرا يدوياً"; textSize = 23f })
        name = field("اسم الكاميرا", "مثال: كاميرا التفاح")
        zone = field("المنطقة", "بستان التفاح / الرمان / الدجاج")
        model = field("الشركة أو الموديل", "Ctronics / Visidom")
        root.addView(TextView(this).apply { text = "بروتوكول الاتصال" })
        protocol = Spinner(this).also {
            it.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, protocols)
            root.addView(it)
        }
        host = field("عنوان IP أو اسم المضيف", "192.168.x.x أو عنوان آمن")
        port = field("المنفذ", "554")
        username = field("اسم المستخدم")
        password = field("كلمة مرور الكاميرا").apply { inputType = 129 }
        status = TextView(this).apply {
            text = "اختبار المنفذ لا يثبت توافق بث الفيديو."
            setPadding(0, 16, 0, 16)
        }
        root.addView(status)
        root.addView(Button(this).apply { text = "اختبار الوصول"; setOnClickListener { testReachability() } })
        root.addView(Button(this).apply { text = "حفظ الكاميرا بشكل مشفّر"; setOnClickListener { saveCamera() } })
        root.addView(Button(this).apply { text = "إغلاق"; setOnClickListener { finish() } })
        setContentView(ScrollView(this).apply { addView(root) })
    }

    private fun valid(): Boolean {
        val p = port.text.toString().toIntOrNull()
        if (name.text.isBlank() || host.text.isBlank() || username.text.isBlank() ||
            password.text.isBlank() || p == null || p !in 1..65535) {
            status.text = "تحقق من الاسم والعنوان والمنفذ واسم المستخدم وكلمة المرور."
            return false
        }
        return true
    }

    private fun testReachability() {
        if (!valid()) return
        val address = host.text.toString().trim()
        val p = port.text.toString().toInt()
        lastTestSucceeded = false
        lastTestHost = null
        lastTestPort = null
        status.text = "جارٍ اختبار الوصول إلى المنفذ…"
        io.execute {
            val connected = try {
                Socket().use { it.connect(InetSocketAddress(address, p), 5000) }
                true
            } catch (_: Exception) { false }
            val result = if (connected) {
                "يمكن الوصول إلى المنفذ " + p + ". هذا لا يؤكد صحة كلمة المرور أو توافق RTSP/ONVIF أو عمل البث."
            } else {
                "تعذر الوصول إلى المنفذ. تحقق من العنوان أو الشبكة أو VPN."
            }
            runOnUiThread {
                lastTestSucceeded = connected
                lastTestHost = if (connected) address else null
                lastTestPort = if (connected) p else null
                status.text = result
            }
        }
    }

    private fun saveCamera() {
        if (!valid()) return
        val currentHost = host.text.toString().trim()
        val currentPort = port.text.toString().toInt()
        if (!lastTestSucceeded || lastTestHost != currentHost || lastTestPort != currentPort) {
            status.text = "يجب نجاح اختبار الوصول أولاً لنفس العنوان والمنفذ قبل الحفظ."
            return
        }
        try {
            val prefs = securePrefs()
            val old = JSONArray(prefs.getString("items", "[]"))
            val item = JSONObject().apply {
                put("id", java.util.UUID.randomUUID().toString())
                put("name", name.text.toString().trim())
                put("zone", zone.text.toString().trim())
                put("model", model.text.toString().trim())
                put("protocol", protocol.selectedItem.toString())
                put("host", host.text.toString().trim())
                put("port", port.text.toString().toInt())
                put("username", username.text.toString().trim())
                put("password", password.text.toString())
                put("enabled", false)
                put("status", "غير مختبرة")
            }
            old.put(item)
            prefs.edit().putString("items", old.toString()).apply()
            password.text.clear()
            status.text = "حُفظت البيانات مشفّرة. الكاميرا غير مفعّلة حتى التحقق من البث والوصول البعيد."
        } catch (e: Exception) {
            status.text = "تعذر الحفظ الآمن: " + (e.message ?: "خطأ")
        }
    }

    override fun onDestroy() {
        io.shutdownNow()
        super.onDestroy()
    }
}
""")

gradle = app / "build.gradle.kts"
g = gradle.read_text()
if "androidx.security:security-crypto" not in g:
    g = g.replace("dependencies {", 'dependencies {\n    implementation("androidx.security:security-crypto:1.1.0-alpha06")', 1)
gradle.write_text(g)

manifest = app / "src/main/AndroidManifest.xml"
m = manifest.read_text()
if "CameraConfigActivity" not in m:
    m = m.replace("</application>", '    <activity android:name=".CameraConfigActivity" android:exported="false" />' + chr(10) + '</application>', 1)
manifest.write_text(m)
print("Manual camera enrollment activity added with encrypted credentials and TCP reachability test.")
