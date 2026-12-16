#!/usr/bin/env python3
from pathlib import Path
root=Path("SmartFarmAI"); app=root/"app"
p=app/"build.gradle.kts"; s=p.read_text()
# Explicitly attach the llama.cpp CMake project to the Android Gradle build.
# Merely setting CMake arguments in defaultConfig does not invoke CMake.
cmake_link = 'externalNativeBuild { cmake { path = file("src/main/cpp/CMakeLists.txt"); version = "3.22.1" } }'
if 'path = file("src/main/cpp/CMakeLists.txt")' not in s:
    s=s.replace("android {", "android {\n    " + cmake_link, 1)
s=s.replace('android {\n    namespace', 'android {\n    ndkVersion = "27.2.12479018"\n    namespace')
# keep NDK version at the android block level
s=s.replace('android {\\n    namespace', 'android {\\n    ndkVersion = "27.2.12479018"\\n    namespace')
s=s.replace('        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"\n','''        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }
        externalNativeBuild { cmake { arguments += listOf("-DGGML_NATIVE=OFF", "-DGGML_OPENMP=OFF", "-DGGML_LLAMAFILE=OFF", "-DLLAMA_OPENSSL=OFF") } }
''')
p.write_text(s)
s=p.read_text().replace('versionCode = 8','versionCode = 9').replace('versionName = "0.5.5"','versionName = "0.6.0"')
if "androidx.work:work-runtime-ktx" not in s:
    s=s.replace("dependencies {", 'dependencies {\n    implementation("androidx.work:work-runtime-ktx:2.10.0")', 1)
for media3_dependency in [
    "androidx.media3:media3-exoplayer:1.5.1",
    "androidx.media3:media3-common:1.5.1",
    "androidx.media3:media3-exoplayer-rtsp:1.5.1",
    "androidx.media3:media3-ui:1.5.1",
]:
    if media3_dependency not in s:
        s=s.replace("dependencies {", f'dependencies {{\n    implementation("{media3_dependency}")', 1)
p.write_text(s)
p=app/"src/main/AndroidManifest.xml"; s=p.read_text()
s=s.replace('<manifest xmlns:android="http://schemas.android.com/apk/res/android">','''<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.RECORD_AUDIO" />''')
s=s.replace('<application android:allowBackup="true"','<application android:largeHeap="true" android:allowBackup="true"'); p.write_text(s)
cpp=app/"src/main/cpp"; cpp.mkdir(parents=True,exist_ok=True)
(cpp/"CMakeLists.txt").write_text("""cmake_minimum_required(VERSION 3.22.1)
project(smartfarm_llama LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_COMMON OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
set(GGML_LLAMAFILE OFF CACHE BOOL "" FORCE)
set(LLAMA_OPENSSL OFF CACHE BOOL "" FORCE)
# Enable vector kernels supported by the Android x86_64 ABI for emulator inference.
if(ANDROID_ABI STREQUAL "x86_64")
    set(GGML_SSE42 ON CACHE BOOL "" FORCE)
endif()
add_subdirectory(../../../../llama.cpp llama-build)
add_library(smartfarm_llama SHARED native-lib.cpp)
target_include_directories(smartfarm_llama PRIVATE ../../../../llama.cpp/include)
target_link_libraries(smartfarm_llama PRIVATE llama android log)
""")
(cpp/"native-lib.cpp").write_text(r'''#include <jni.h>
#include <android/log.h>
#include <string>
#include <vector>
#include <mutex>
#include "llama.h"
static llama_model* model=nullptr;
static llama_context* context=nullptr;
static const llama_vocab* vocab=nullptr;
static std::mutex guard;
static llama_context* make_context() {
    auto p=llama_context_default_params(); p.n_ctx=2048; p.n_batch=512; p.n_threads=4; p.n_threads_batch=4;
    return llama_init_from_model(model,p);
}
extern "C" JNIEXPORT jboolean JNICALL Java_com_smartfarm_ai_LocalFarmAi_nativeLoadModel(JNIEnv* env,jobject,jstring jpath) {
    std::lock_guard<std::mutex> lock(guard);
    const char* path=env->GetStringUTFChars(jpath,nullptr);
    llama_backend_init(); auto p=llama_model_default_params();
    model=llama_model_load_from_file(path,p); env->ReleaseStringUTFChars(jpath,path);
    if(!model) return JNI_FALSE;
    context=make_context(); if(!context){llama_model_free(model);model=nullptr;return JNI_FALSE;}
    vocab=llama_model_get_vocab(model); return JNI_TRUE;
}
extern "C" JNIEXPORT jstring JNICALL Java_com_smartfarm_ai_LocalFarmAi_nativeGenerate(JNIEnv* env,jobject,jstring jprompt,jint max_tokens) {
    __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER start");
    std::lock_guard<std::mutex> lock(guard);
    if(!model||!context||!vocab) return env->NewStringUTF("النموذج المحلي غير محمّل.");
    __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER context_reset_start");
    llama_free(context); context=make_context(); if(!context) return env->NewStringUTF("ذاكرة الهاتف غير كافية.");
    __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER context_ready");
    const char* raw=env->GetStringUTFChars(jprompt,nullptr);
    std::string prompt="<|im_start|>system\nأنت مساعد ذكاء اصطناعي عام وخبير في هذه المزرعة. أجب عن الأسئلة العامة والعلمية واليومية، وكن خبيراً زراعياً عند الحديث عن المزرعة. استخدم العربية الواضحة أو اللهجة الجزائرية عند طلبها. لا تخترع قياسات أو تشخيصاً مؤكداً دون أدلة، وميّز بين الحقيقة والاحتمال. لا تنفذ أي إجراء مادي؛ قدّم توصيات وانتظر قرار المستخدم.\n<|im_end|>\n<|im_start|>user\n";
    prompt+=raw; prompt+="\n<|im_end|>\n<|im_start|>assistant\n"; env->ReleaseStringUTFChars(jprompt,raw);
    int32_t needed=-llama_tokenize(vocab,prompt.c_str(),(int32_t)prompt.size(),nullptr,0,true,true);
    if(needed<=0) return env->NewStringUTF("تعذر تجهيز السؤال.");
    std::vector<llama_token> tokens(needed);
    int32_t n=llama_tokenize(vocab,prompt.c_str(),(int32_t)prompt.size(),tokens.data(),(int32_t)tokens.size(),true,true);
    if(n<0) return env->NewStringUTF("تعذر تحويل السؤال.");
    __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER prompt_tokens=%d",n);
    auto batch=llama_batch_init(n,0,1); batch.n_tokens=n;
    for(int i=0;i<n;i++){batch.token[i]=tokens[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=(i==n-1);}
    if(llama_decode(context,batch)!=0){llama_batch_free(batch);return env->NewStringUTF("تعذر تشغيل النموذج؛ قد تكون الذاكرة غير كافية.");}
    llama_batch_free(batch);
    auto sampler=llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(sampler,llama_sampler_init_temp(0.65f)); llama_sampler_chain_add(sampler,llama_sampler_init_dist(42));
    std::string out; std::vector<char> piece(8192); int pos=n;
    __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER generation_start max_tokens=%d",max_tokens);
    for(int i=0;i<max_tokens;i++){
        if(i%4==0) __android_log_print(ANDROID_LOG_INFO,"SmartFarmAI","LOCAL_INFER generated_tokens=%d",i);
        llama_token t=llama_sampler_sample(sampler,context,-1); if(llama_vocab_is_eog(vocab,t)) break;
        int count=llama_token_to_piece(vocab,t,piece.data(),(int)piece.size(),0,true); if(count>0)out.append(piece.data(),count);
        auto b=llama_batch_init(1,0,1); b.n_tokens=1;b.token[0]=t;b.pos[0]=pos++;b.n_seq_id[0]=1;b.seq_id[0][0]=0;b.logits[0]=true;
        if(llama_decode(context,b)!=0){llama_batch_free(b);break;} llama_batch_free(b);
    }
    llama_sampler_free(sampler); return env->NewStringUTF(out.c_str());
}
''')
(app/"src/main/java/com/smartfarm/ai/LocalFarmAi.kt").write_text("""package com.smartfarm.ai
import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.sync.withLock
import java.io.File
object LocalFarmAi {
    private const val MODEL="Qwen2.5-3B-Instruct-Q4_K_M.gguf"
    @Volatile private var ready=false
    private val loadMutex = kotlinx.coroutines.sync.Mutex()
    private external fun nativeLoadModel(path:String):Boolean
    private external fun nativeGenerate(prompt:String,maxTokens:Int):String
    init { System.loadLibrary("smartfarm_llama") }
    suspend fun prepare(context:Context,status:(String)->Unit):Boolean=withContext(Dispatchers.IO){
        loadMutex.withLock {
            if (ready) return@withLock true
            try {
                val target=File(context.filesDir,MODEL)
                if(!target.exists()||target.length()<1_000_000_000L){
                    status("تهيئة النموذج المدمج داخل التطبيق… قد تستغرق دقائق في أول تشغيل")
                    val tmp=File(context.filesDir,MODEL+".tmp")
                    context.assets.open(MODEL).buffered().use{input->tmp.outputStream().buffered().use{output->input.copyTo(output,1024*1024)}}
                    if(!tmp.renameTo(target)){tmp.copyTo(target,true);tmp.delete()}
                }
                status("تحميل نموذج الذكاء الاصطناعي إلى الذاكرة…")
                ready=nativeLoadModel(target.absolutePath)
                ready
            } catch(_:Throwable){ready=false;false}
        }
    }
    suspend fun ask(text:String):String=withContext(Dispatchers.IO){
        if(!ready) return@withContext "النموذج المحلي غير جاهز."
        try{nativeGenerate(text,512)}catch(e:Throwable){"تعذر التحليل: "+(e.message?:"خطأ غير معروف")}
    }
}
""")
(app/"src/main/java/com/smartfarm/ai/WeatherService.kt").write_text("""package com.smartfarm.ai
import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
data class FarmWeather(val place:String,val temp:Double,val humidity:Int,val wind:Double,val rain:Double,val high:Double,val low:Double,val updated:Long,val cached:Boolean)
object WeatherService {
 private const val PREFS="weather_cache"
 private const val FARM_LAT=35.798002
 private const val FARM_LON=5.912294
 fun load(context:Context):FarmWeather=try{
  val url=String.format(java.util.Locale.US,"https://api.open-meteo.com/v1/forecast?latitude=%.6f&longitude=%.6f&current=temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m&daily=temperature_2m_max,temperature_2m_min&forecast_days=1&timezone=auto",FARM_LAT,FARM_LON)
  val data=json(url);val c=data.getJSONObject("current");val d=data.getJSONObject("daily");val now=System.currentTimeMillis()
  val result=FarmWeather("مزرعة جميلة وذكية",c.getDouble("temperature_2m"),c.getInt("relative_humidity_2m"),c.getDouble("wind_speed_10m"),c.getDouble("precipitation"),d.getJSONArray("temperature_2m_max").getDouble(0),d.getJSONArray("temperature_2m_min").getDouble(0),now,false)
  context.getSharedPreferences(PREFS,0).edit().putString("json",data.toString()).putString("place",result.place).putLong("updated",now).apply();result
 }catch(e:Exception){
  val p=context.getSharedPreferences(PREFS,0);val raw=p.getString("json",null)?:throw e;val d=JSONObject(raw);val c=d.getJSONObject("current");val day=d.getJSONObject("daily")
  FarmWeather(p.getString("place","المزرعة")!!,c.getDouble("temperature_2m"),c.getInt("relative_humidity_2m"),c.getDouble("wind_speed_10m"),c.getDouble("precipitation"),day.getJSONArray("temperature_2m_max").getDouble(0),day.getJSONArray("temperature_2m_min").getDouble(0),p.getLong("updated",0),true)
 }
 private fun json(url:String):JSONObject{val c=URL(url).openConnection() as HttpURLConnection;c.connectTimeout=12000;c.readTimeout=15000;return try{JSONObject(c.inputStream.bufferedReader().use{it.readText()})}finally{c.disconnect()}}
}
""")
main=app/"src/main/java/com/smartfarm/ai/MainActivity.kt"; s=main.read_text()
for _imp in [
    "import androidx.compose.foundation.verticalScroll",
    "import androidx.compose.foundation.rememberScrollState",
    "import androidx.compose.material3.OutlinedButton",
]:
    if _imp not in s:
        s=s.replace("package com.smartfarm.ai", "package com.smartfarm.ai" + chr(10) + _imp, 1)
if "import kotlinx.coroutines.Dispatchers" not in s:s=s.replace("import kotlinx.coroutines.launch\n","import kotlinx.coroutines.launch\nimport kotlinx.coroutines.Dispatchers\nimport kotlinx.coroutines.withContext\n")
if "import androidx.work.WorkManager" not in s:
    s=s.replace("import android.os.Bundle\n","import android.os.Bundle\nimport androidx.work.WorkManager\nimport androidx.work.ExistingPeriodicWorkPolicy\nimport androidx.work.PeriodicWorkRequestBuilder\nimport java.util.concurrent.TimeUnit\n")
s=s.replace("        db = FarmDatabase.get(this)\n", """        db = FarmDatabase.get(this)
        val dailyReport = PeriodicWorkRequestBuilder<DailyReportWorker>(24, TimeUnit.HOURS)
            .setInitialDelay(24, TimeUnit.HOURS).build()
        WorkManager.getInstance(applicationContext).enqueueUniquePeriodicWork(
            "smartfarm-daily-report", ExistingPeriodicWorkPolicy.KEEP, dailyReport
        )
""")
s=s.replace('listOf("الرئيسية", "الأشجار", "المشكلات", "السقي", "الدواجن", "الخزان", "الكهرباء", "الكلاب", "المالية", "المخزون", "ملاحظات", "المهام")','listOf("الرئيسية", "الأشجار", "المشكلات", "السقي", "الدواجن", "الخزان", "الكهرباء", "الكلاب", "المالية", "المخزون", "ملاحظات", "المهام", "الذكاء", "الطقس", "التقرير", "الكاميرات")')
s=s.replace('listOf("⌂","🌳","⚠","💧","🥚","🚰","⚡","🐕","💰","📦","📷","✓")[index]','listOf("⌂","🌳","⚠","💧","🥚","🚰","⚡","🐕","💰","📦","📷","✓","🧠","☀","📊","📹")[index]')
s=s.replace('            else -> TaskScreen(tasks, dao, Modifier.padding(padding))','''            11 -> TaskScreen(tasks, dao, Modifier.padding(padding))
            12 -> AiScreen(dao, Modifier.padding(padding))
            13 -> WeatherScreen(Modifier.padding(padding))\n            14 -> DailyReportScreen(Modifier.padding(padding))
            15 -> CameraSettingsScreen(Modifier.padding(padding))
            else -> CameraSettingsScreen(Modifier.padding(padding))''')
if "private fun AiScreen(" not in s:s+="""
 
 @Composable
 private fun AiScreen(dao:FarmDao,modifier:Modifier=Modifier){
  val trees by dao.observeTrees().collectAsState(initial=emptyList())
  val issues by dao.observeIssues().collectAsState(initial=emptyList())
  Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(14.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
   Text("تحليلات ومتابعة المزرعة",style=MaterialTheme.typography.headlineSmall)
   Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
    Text("ملخص المزرعة",style=MaterialTheme.typography.titleMedium)
    Text("الأشجار المسجلة: "+trees.size)
    Text("المشكلات المفتوحة: "+issues.count{it.status=="مفتوحة"})
   }}
   Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
    Text("المراقبة والتحليل",style=MaterialTheme.typography.titleMedium)
    Text("تبقى متابعة الطقس وسجلات المزرعة والتنبيهات متاحة. تحليل الكاميرات يتطلب اتصال الكاميرا وتوافق بثها؛ لا نعرض نتيجة تحليل قبل استلام صورة أو بيانات فعلية.")
   }}
   Text("تمت إزالة دردشة المساعد المحلي من واجهة التطبيق. تبقى مهام التحليل الخلفية وتقارير المزرعة منفصلة عن الدردشة.",style=MaterialTheme.typography.bodyMedium)
  }
 }

@Composable
private fun WeatherScreen(modifier:Modifier=Modifier){
 val context=androidx.compose.ui.platform.LocalContext.current;var weather by remember{mutableStateOf<FarmWeather?>(null)}
 var error by remember{mutableStateOf("")};var loading by remember{mutableStateOf(false)};val scope=rememberCoroutineScope()
 fun refresh(){loading=true;error="";scope.launch{try{weather=withContext(Dispatchers.IO){WeatherService.load(context)}}catch(e:Exception){error=e.message?:"تعذر جلب الطقس"};loading=false}}
 LaunchedEffect(Unit){refresh()}
 Column(modifier.fillMaxSize().padding(14.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
  Text("طقس المزرعة",style=MaterialTheme.typography.headlineSmall)
  Button(onClick={refresh()},enabled=!loading,modifier=Modifier.fillMaxWidth()){Text(if(loading)"جارٍ التحديث…" else "تحديث الطقس")}
  weather?.let{w->Card(Modifier.fillMaxWidth()){Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
   Text(w.place,style=MaterialTheme.typography.titleLarge);Text(w.temp.toString()+"°C",style=MaterialTheme.typography.headlineLarge)
   Text("الرطوبة "+w.humidity+"% • الرياح "+w.wind+" كم/س • الأمطار "+w.rain+" مم")
   Text("العظمى "+w.high+"°C • الصغرى "+w.low+"°C")
   Text(if(w.cached)"بيانات مخزنة — آخر تحديث "+java.text.DateFormat.getDateTimeInstance().format(java.util.Date(w.updated)) else "بيانات مباشرة • "+java.text.DateFormat.getDateTimeInstance().format(java.util.Date(w.updated)),style=MaterialTheme.typography.bodySmall)
  }}
   Text("توقعات الأيام السبعة القادمة",style=MaterialTheme.typography.titleMedium)
   w.forecast.forEach{day->
    Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(3.dp)){
     Text(day.date,style=MaterialTheme.typography.titleSmall)
     Text("العظمى "+day.high+"°C • الصغرى "+day.low+"°C")
     Text("الأمطار "+day.rain+" مم • احتمالها "+day.rainProbability+"% • أقصى رياح "+day.windMax+" كم/س")
    }}
   }
   val advice=FarmWeatherAdvisor.evaluate(w)
   Text("التنبيهات والتوصيات الزراعية",style=MaterialTheme.typography.titleMedium)
   advice.forEach{item->
    Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(4.dp)){
     Text(item.level+" • "+item.subject,style=MaterialTheme.typography.labelLarge)
     Text(item.title,style=MaterialTheme.typography.titleMedium)
     Text(item.details,style=MaterialTheme.typography.bodyMedium)
    }}
   }
  }
  if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  Text("المصدر Open-Meteo. عند انقطاع الإنترنت تظهر آخر قراءة محفوظة مع وقت تحديثها.",style=MaterialTheme.typography.bodySmall)
 }
}

@Composable
private fun DailyReportScreen(modifier:Modifier=Modifier){
 val context=androidx.compose.ui.platform.LocalContext.current
 var report by remember{mutableStateOf(context.getSharedPreferences("daily_report",0).getString("report","")?:"")}
 var reportDate by remember{mutableStateOf(context.getSharedPreferences("daily_report",0).getString("date","")?:"")}
 var status by remember{mutableStateOf("يُنشأ تقرير محلي تلقائياً كل 24 ساعة بعد التهيئة الأولى.")}
 var busy by remember{mutableStateOf(false)}
 val scope=rememberCoroutineScope()
 Button(onClick={if(!busy){busy=true;status="جارٍ إنشاء التقرير…";scope.launch{
  try{
   val ready=LocalFarmAi.prepare(context){status=it}
   if(!ready)throw IllegalStateException("النموذج المحلي غير جاهز")
   val weather=try{withContext(Dispatchers.IO){WeatherService.load(context)}}catch(_:Exception){null}
   val weatherText=if(weather==null)"الطقس غير متاح" else "الطقس: "+weather.temp+"°C، رطوبة "+weather.humidity+"%، رياح "+weather.wind+" كم/س، أمطار "+weather.rain+" مم."
   val text=LocalFarmAi.ask("اكتب تقرير متابعة يومي للمزرعة بالعربية: ملخص، الطقس وتأثيره، المشكلات، السقي والتوصيات. لا تخترع قياسات. المزرعة 544 تفاح و160 رمان قابسي و50 زيتون أربكينا و6 إجاص. "+weatherText+" لا توجد قراءات حساسات أخرى متاحة.")
   val now=System.currentTimeMillis();val date=java.text.SimpleDateFormat("yyyy-MM-dd",java.util.Locale.US).format(java.util.Date(now))
   context.getSharedPreferences("daily_report",0).edit().putString("date",date).putString("report",text).putLong("created",now).apply()
   report=text;reportDate=date;status="تم إنشاء التقرير وحفظه على الهاتف."
  }catch(e:Exception){status=e.message?:"تعذر إنشاء التقرير"}
  busy=false
 } }},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text(if(busy)"جارٍ إنشاء التقرير…" else "إنشاء تقرير الآن")}
 Column(modifier.fillMaxSize().padding(14.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
  Text("التقرير اليومي الذكي",style=MaterialTheme.typography.headlineSmall)
  Text(status,style=MaterialTheme.typography.bodySmall)
  if(reportDate.isNotBlank())Text("تاريخ التقرير: "+reportDate,style=MaterialTheme.typography.titleMedium)
  if(report.isNotBlank())Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp)){Text(report)}}
 }
}
"""
main.write_text(s)
worker=app/"src/main/java/com/smartfarm/ai/DailyReportWorker.kt"
worker.write_text("""package com.smartfarm.ai
import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.smartfarm.ai.data.FarmDatabase
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class DailyReportWorker(context:Context,params:WorkerParameters):CoroutineWorker(context,params){
 override suspend fun doWork():Result { return try {
  if(!LocalFarmAi.prepare(applicationContext){}) return Result.retry()
  val dao=FarmDatabase.get(applicationContext).farmDao()
  val trees=dao.observeTrees().first()
  val issues=dao.observeIssues().first()
  val weather=try{withContext(Dispatchers.IO){WeatherService.load(applicationContext)}}catch(_:Exception){null}
  val weatherText=if(weather==null)"بيانات الطقس غير متاحة أو لا توجد قراءة محفوظة." else "الطقس في "+weather.place+": الحرارة "+weather.temp+" مئوية، الرطوبة "+weather.humidity+" بالمئة، الرياح "+weather.wind+" كم/س، الأمطار "+weather.rain+" مم، العظمى "+weather.high+" والصغرى "+weather.low+"."
  val prompt="أنشئ تقرير متابعة يومي للمزرعة باللغة العربية، منظماً إلى: ملخص الحالة، الطقس وتأثيره المحتمل، المشكلات التي تحتاج متابعة، أعمال السقي، والتوصيات. لا تخترع قياسات أو أحداثاً غير مسجلة، واكتب بوضوح عندما لا تتوفر بيانات.\\nالمزرعة: 544 تفاح، 160 رمان قابسي، 50 زيتون أربكينا، 6 إجاص. الأشجار المسجلة في قاعدة البيانات: "+trees.size+". المشكلات المفتوحة: "+issues.count{it.status=="مفتوحة"}+". "+weatherText+" لا توجد قراءات حساسات أو سجل سقي جديد مرفق لهذا التقرير إلا إذا وردت في البيانات."
  val report=LocalFarmAi.ask(prompt)
  val now=System.currentTimeMillis()
  val date=SimpleDateFormat("yyyy-MM-dd",Locale.US).format(Date(now))
  applicationContext.getSharedPreferences("daily_report",Context.MODE_PRIVATE).edit().putString("date",date).putString("report",report).putLong("created",now).apply()
  Result.success()
 }catch(_:Exception){Result.retry()}
 }
}
""")
with (root/"README.md").open("a") as f:f.write("\n\n## AI and weather\nQwen2.5-3B-Instruct GGUF Q4_K_M is packaged in APK assets and run locally with llama.cpp. Weather data comes from Open-Meteo and the last successful reading is cached for offline display. The model needs significant free storage and RAM; physical-device testing is required.\n")
print("Hybrid AI/weather source patch applied.")


# Modern visual system: calm agricultural palette, stronger hierarchy and rounded surfaces.
from pathlib import Path as _Path
import re as _re
_theme_files=list(app.rglob("*Theme.kt"))
for _tf in _theme_files:
    _src=_tf.read_text()
    _pkg=_re.search(r"(?m)^package\s+([\w.]+)",_src)
    if not _pkg or "MaterialTheme" not in _src:
        continue
    _package=_pkg.group(1)
    _modern=f'''package {_package}

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.material3.Shapes
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.shape.RoundedCornerShape

private val FarmLight = lightColorScheme(
    primary = Color(0xFF246B45),
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFD9F1E1),
    onPrimaryContainer = Color(0xFF092F1C),
    secondary = Color(0xFF8A6336),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = Color(0xFFF4E4CE),
    onSecondaryContainer = Color(0xFF2D1B08),
    tertiary = Color(0xFF397A83),
    background = Color(0xFFF5F7F2),
    onBackground = Color(0xFF1A211B),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF1A211B),
    surfaceVariant = Color(0xFFE9EEE7),
    onSurfaceVariant = Color(0xFF465248),
    outline = Color(0xFFD5DED4),
    error = Color(0xFFBA1A1A)
)
private val FarmDark = darkColorScheme(
    primary = Color(0xFF8ED5A6),
    onPrimary = Color(0xFF06391F),
    primaryContainer = Color(0xFF185333),
    onPrimaryContainer = Color(0xFFC0F0CC),
    secondary = Color(0xFFE4C49A),
    tertiary = Color(0xFF9DD4DC),
    background = Color(0xFF101713),
    surface = Color(0xFF17211B),
    surfaceVariant = Color(0xFF29352D),
    onSurface = Color(0xFFE5EEE7),
    onBackground = Color(0xFFE5EEE7),
    onSurfaceVariant = Color(0xFFC0CCC2),
    outline = Color(0xFF46554A)
)
private val FarmShapes = Shapes(
    extraSmall = RoundedCornerShape(10.dp),
    small = RoundedCornerShape(14.dp),
    medium = RoundedCornerShape(20.dp),
    large = RoundedCornerShape(26.dp),
    extraLarge = RoundedCornerShape(30.dp)
)

@Composable
fun SmartFarmAITheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit
) {{
    MaterialTheme(
        colorScheme = if (darkTheme) FarmDark else FarmLight,
        shapes = FarmShapes,
        content = content
    )
}}
'''
    _tf.write_text(_modern)
    break


# Append a multi-camera manager with saved entries and per-camera connection tests.
camera_ui = r''' 
private data class FarmCameraEntry(
    val id: String,
    val name: String,
    val type: String,
    val zone: String,
    val host: String,
    val port: Int,
    val rtspPath: String,
    val protocol: String,
    val username: String,
    val password: String,
    val reachable: Boolean
)

@Composable
private fun CameraSettingsScreen(modifier: Modifier = Modifier) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember {
        androidx.security.crypto.EncryptedSharedPreferences.create(
            context, "farm_cameras",
            androidx.security.crypto.MasterKey.Builder(context)
                .setKeyScheme(androidx.security.crypto.MasterKey.KeyScheme.AES256_GCM).build(),
            androidx.security.crypto.EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            androidx.security.crypto.EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
    }
    val cameras = remember { androidx.compose.runtime.mutableStateListOf<FarmCameraEntry>() }
    var name by remember { mutableStateOf("") }
    var type by remember { mutableStateOf("كاميرا IP") }
    var zone by remember { mutableStateOf("") }
    var editId by remember { mutableStateOf<String?>(null) }
    var host by remember { mutableStateOf("") }
    var port by remember { mutableStateOf("554") }
    var rtspPath by remember { mutableStateOf("") }
    var previewCamera by remember { mutableStateOf<FarmCameraEntry?>(null) }
    var protocol by remember { mutableStateOf("RTSP") }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var testing by remember { mutableStateOf(false) }
    var tested by remember { mutableStateOf(false) }
    var testedHost by remember { mutableStateOf<String?>(null) }
    var testedPort by remember { mutableStateOf<Int?>(null) }
    var testedPath by remember { mutableStateOf<String?>(null) }
    var testedProtocol by remember { mutableStateOf<String?>(null) }
    var testedUsername by remember { mutableStateOf<String?>(null) }
    var testedPassword by remember { mutableStateOf<String?>(null) }
    var message by remember { mutableStateOf("أضف كاميرتك يدوياً، ثم اختبر الاتصال قبل حفظها.") }
    val scope = rememberCoroutineScope()

    LaunchedEffect(Unit) {
        val raw = prefs.getString("camera_list", "[]") ?: "[]"
        try {
            val array = org.json.JSONArray(raw)
            for (i in 0 until array.length()) {
                val o = array.getJSONObject(i)
                cameras.add(FarmCameraEntry(
                    o.optString("id"), o.optString("name"), o.optString("type"), o.optString("zone"),
                    o.optString("host"), o.optInt("port", 554), o.optString("rtspPath"), o.optString("protocol"),
                    o.optString("username"), o.optString("password"), o.optBoolean("reachable")
                ))
            }
        } catch (_: Exception) { message = "تعذر قراءة قائمة الكاميرات المحفوظة." }
    }

    fun persist() {
        val array = org.json.JSONArray()
        cameras.forEach { cam ->
            array.put(org.json.JSONObject().put("id", cam.id).put("name", cam.name)
                 .put("type", cam.type).put("zone", cam.zone).put("host", cam.host).put("port", cam.port)
                .put("rtspPath", cam.rtspPath).put("protocol", cam.protocol).put("username", cam.username)
                .put("password", cam.password).put("reachable", cam.reachable))
        }
        prefs.edit().putString("camera_list", array.toString()).apply()
    }

    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("كاميرات المزرعة", style = MaterialTheme.typography.headlineSmall)
        Text("أضف كاميرات المزرعة وحدد المنطقة، ويمكنك تعديل بيانات كل كاميرا أو حذفها.", style = MaterialTheme.typography.bodyMedium)
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("إضافة كاميرا", style = MaterialTheme.typography.titleMedium)
                OutlinedTextField(name, { name = it }, modifier = Modifier.fillMaxWidth(), label = { Text("اسم الكاميرا (مثلاً: كاميرا الخزان)") }, singleLine = true)
                OutlinedTextField(type, { type = it }, modifier = Modifier.fillMaxWidth(), label = { Text("الشركة أو النوع (Somfy / Ctronics / IP)") }, singleLine = true)
                OutlinedTextField(zone, { zone = it }, modifier = Modifier.fillMaxWidth(), label = { Text("المنطقة أو الاتجاه (مثلاً: بستان التفاح)") }, singleLine = true)
                OutlinedTextField(host, { host = it.trim(); tested = false }, modifier = Modifier.fillMaxWidth(), label = { Text("عنوان IP أو اسم المضيف") }, placeholder = { Text("مثال: 192.168.1.100") }, singleLine = true)
                OutlinedTextField(port, { port = it.filter(Char::isDigit).take(5); tested = false }, modifier = Modifier.fillMaxWidth(), label = { Text("المنفذ") }, placeholder = { Text("RTSP: 554  •  HTTP: 80") }, singleLine = true)
                OutlinedTextField(rtspPath, { rtspPath = it.trim(); tested = false }, modifier = Modifier.fillMaxWidth(), label = { Text("مسار RTSP (من دليل الكاميرا فقط)") }, placeholder = { Text("أدخل المسار الموثق من الشركة") }, singleLine = true)
                OutlinedTextField(protocol, { protocol = it.uppercase().take(12); tested = false }, modifier = Modifier.fillMaxWidth(), label = { Text("البروتوكول (RTSP / ONVIF / HTTP)") }, singleLine = true)
                OutlinedTextField(username, { username = it; tested = false }, modifier = Modifier.fillMaxWidth(), label = { Text("اسم المستخدم") }, singleLine = true)
                OutlinedTextField(password, { password = it; tested = false }, modifier = Modifier.fillMaxWidth(), label = { Text("كلمة مرور الكاميرا") }, singleLine = true,
                    visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation())
                Text(message, color = if (tested) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant)
                Button(onClick = {
                    val p = port.toIntOrNull()
                    val testHost = host.trim()
                    val testPath = rtspPath.trim()
                    val testProtocol = protocol.trim().uppercase()
                    val testUsername = username
                    val testPassword = password
                    if (testHost.isBlank() || testUsername.isBlank() || testPassword.isBlank() || p == null || p !in 1..65535) {
                        tested = false
                        testedHost = null; testedPort = null; testedPath = null
                        testedProtocol = null; testedUsername = null; testedPassword = null
                        message = "أدخل العنوان والمنفذ وبيانات الدخول قبل الاختبار."
                    } else {
                        testing = true; tested = false
                        testedHost = null; testedPort = null; testedPath = null
                        testedProtocol = null; testedUsername = null; testedPassword = null
                        message = "جارٍ اختبار الوصول الشبكي…"
                        scope.launch {
                            val ok = withContext(Dispatchers.IO) {
                                try { java.net.Socket().use { it.connect(java.net.InetSocketAddress(testHost, p), 4000) }; true }
                                catch (_: Exception) { false }
                            }
                            testing = false
                            tested = ok
                            testedHost = if (ok) testHost else null
                            testedPort = if (ok) p else null
                            testedPath = if (ok) testPath else null
                            testedProtocol = if (ok) testProtocol else null
                            testedUsername = if (ok) testUsername else null
                            testedPassword = if (ok) testPassword else null
                            message = if (ok) "تم الوصول إلى المنفذ. هذا اختبار شبكة فقط، ولا يؤكد صحة بيانات الدخول أو توافق البث." else "فشل الوصول. تحقق من الشبكة والعنوان والمنفذ."
                        }
                    }
                }, enabled = !testing, modifier = Modifier.fillMaxWidth()) {
                    Text(if (testing) "جارٍ الاختبار…" else "اختبار الاتصال")
                }
                Button(onClick = {
                    val p = port.toIntOrNull()
                    if (name.isBlank() || host.isBlank() || username.isBlank() || password.isBlank() || p == null || p !in 1..65535) {
                        message = "أكمل الاسم والعنوان والمنفذ واسم المستخدم وكلمة المرور."
                    } else if (!tested || testedHost != host.trim() || testedPort != p ||
                        testedPath != rtspPath.trim() || testedProtocol != protocol.trim().uppercase() ||
                        testedUsername != username || testedPassword != password) {
                        message = "تغيّرت بيانات الاتصال بعد الاختبار. أعد الاختبار قبل الحفظ."
                    } else {
                        val id = editId ?: java.util.UUID.randomUUID().toString()
                        val entry = FarmCameraEntry(id, name.trim(), type.trim(), zone.trim(), host.trim(), p, rtspPath.trim(), protocol.trim(), username, password, false)
                        val existing = cameras.indexOfFirst { it.id == id }
                        if (existing >= 0) cameras[existing] = entry else cameras.add(entry)
                        persist()
                        editId = null
                        name = ""; type = "كاميرا IP"; zone = ""; host = ""; port = "554"; rtspPath = ""; protocol = "RTSP"
                        username = ""; password = ""; tested = false
                        message = "تم حفظ بيانات الكاميرا."
                    }
                }, enabled = !testing, modifier = Modifier.fillMaxWidth()) { Text("حفظ وإضافة الكاميرا") }
                Text("مهم: اختبار المنفذ يؤكد الوصول الشبكي فقط. يلزم اختبار RTSP/ONVIF وعرض الصورة بشكل مستقل قبل اعتماد التوافق.", style = MaterialTheme.typography.bodySmall)
            }
        }
        Text("الكاميرات المحفوظة (" + cameras.size + ")", style = MaterialTheme.typography.titleLarge)
        if (cameras.isEmpty()) {
            Card(Modifier.fillMaxWidth()) { Text("لا توجد كاميرات مضافة بعد.", Modifier.padding(16.dp), style = MaterialTheme.typography.bodyMedium) }
        } else {
            cameras.toList().forEach { cam ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(cam.name, style = MaterialTheme.typography.titleMedium)
                        Text(cam.type + "  •  " + cam.protocol, style = MaterialTheme.typography.bodySmall)
                        if (cam.zone.isNotBlank()) Text("المنطقة: " + cam.zone, style = MaterialTheme.typography.bodySmall)
                        Text(cam.host + ":" + cam.port, style = MaterialTheme.typography.bodyMedium)
                        Text("تم اختبار الوصول الشبكي فقط؛ لم يتم تأكيد بث الفيديو.", color = MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.bodySmall)
                        if (cam.protocol.equals("RTSP", ignoreCase = true) && cam.rtspPath.isNotBlank()) {
                            OutlinedButton(onClick = { previewCamera = cam }, modifier = Modifier.fillMaxWidth()) { Text("عرض بث RTSP") }
                        }
                        OutlinedButton(onClick = {
                            editId = cam.id
                            name = cam.name; type = cam.type; zone = cam.zone
                            host = cam.host; port = cam.port.toString(); rtspPath = cam.rtspPath; protocol = cam.protocol
                            username = cam.username; password = cam.password
                            tested = false
                            testedHost = null; testedPort = null; testedPath = null
                            testedProtocol = null; testedUsername = null; testedPassword = null
                            message = "عدّل البيانات ثم اختبر الاتصال واحفظها."
                        }, modifier = Modifier.fillMaxWidth()) { Text("تعديل البيانات") }
                        OutlinedButton(onClick = {
                            cameras.removeAll { it.id == cam.id }; persist()
                            if (editId == cam.id) editId = null
                            message = "تم حذف " + cam.name
                        }, modifier = Modifier.fillMaxWidth()) { Text("حذف الكاميرا") }
                    }
                }
            }
        }
    }
    previewCamera?.let { cam ->
        if (cam.protocol.equals("RTSP", ignoreCase = true) && cam.rtspPath.isNotBlank()) {
            RtspCameraPreview(cam, onClose = { previewCamera = null })
        }
    }
}
'''
main.write_text(main.read_text() + camera_ui + r""" 
@Composable
private fun RtspCameraPreview(camera: FarmCameraEntry, onClose: () -> Unit) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val player = remember(camera.id) {
        val path = if (camera.rtspPath.startsWith("/")) camera.rtspPath else "/" + camera.rtspPath
        val uri = android.net.Uri.parse(
            "rtsp://${android.net.Uri.encode(camera.username)}:${android.net.Uri.encode(camera.password)}@${camera.host}:${camera.port}${path}"
        )
        androidx.media3.exoplayer.ExoPlayer.Builder(context).build().apply {
            val item = androidx.media3.common.MediaItem.fromUri(uri)
            val source = androidx.media3.exoplayer.rtsp.RtspMediaSource.Factory()
                .setForceUseRtpTcp(true).createMediaSource(item)
            setMediaSource(source)
            prepare()
            playWhenReady = true
        }
    }
    androidx.compose.runtime.DisposableEffect(player) { onDispose { player.release() } }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("بث مباشر: ${camera.name}", style = MaterialTheme.typography.titleMedium)
            androidx.compose.ui.viewinterop.AndroidView(
                factory = { viewContext -> androidx.media3.ui.PlayerView(viewContext).apply { this.player = player } },
                update = { it.player = player },
                modifier = Modifier.fillMaxWidth().height(220.dp)
            )
            Text("إذا لم يبدأ العرض، تحقق من مسار RTSP وصلاحيات البث واتصال الهاتف بالشبكة المحلية أو VPN. لا تفتح منفذ الكاميرا للعامة.", style = MaterialTheme.typography.bodySmall)
            OutlinedButton(onClick = onClose, modifier = Modifier.fillMaxWidth()) { Text("إغلاق العرض") }
        }
    }
}
""")