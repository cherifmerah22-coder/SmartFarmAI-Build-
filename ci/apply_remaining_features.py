#!/usr/bin/env python3
from pathlib import Path
root=Path("SmartFarmAI");app=root/"app";main=app/"src/main/java/com/smartfarm/ai/MainActivity.kt"
s=main.read_text(encoding="utf-8")
for imp in (
    "import androidx.compose.foundation.layout.Box",
    "import androidx.compose.foundation.layout.verticalScroll",
    "import kotlinx.coroutines.Dispatchers",
    "import kotlinx.coroutines.withContext",
    "import androidx.compose.material3.DropdownMenu",
    "import androidx.compose.material3.DropdownMenuItem",
):
    if imp not in s:
        s=s.replace("package com.smartfarm.ai", "package com.smartfarm.ai\n"+imp, 1)
old='listOf("الرئيسية", "الأشجار", "المشكلات", "السقي", "الدواجن", "الخزان", "الكهرباء", "الكلاب", "المالية", "المخزون", "ملاحظات", "المهام", "الذكاء", "الطقس", "التقرير", "الكاميرات")'
new='listOf("الرئيسية", "الأشجار", "المشكلات", "السقي", "الدواجن", "الخزان", "الكهرباء", "الكلاب", "المالية", "المخزون", "ملاحظات", "المهام", "التحليل والتنبيهات", "الطقس", "التقرير", "الكاميرات", "المساعد السحابي", "سجل المزرعة")'
base='listOf("الرئيسية", "الأشجار", "المشكلات", "السقي", "الدواجن", "الخزان", "الكهرباء", "الكلاب", "المالية", "المخزون", "ملاحظات", "المهام")'
if old in s: s=s.replace(old,new,1)
elif base in s: s=s.replace(base,new,1)
elif new not in s: raise SystemExit("Navigation labels not found in recovered source")
old_icons='listOf("⌂","♧","⚠","◉","◍","▤","ϟ","⌁","◈","▦","✎","✓","✧","☼","▥","▣")[index]'
base_icons='listOf("⌂","🌳","⚠","💧","🥚","🚰","⚡","🐕","💰","📦","📷","✓")[index]'
new_icons='listOf("🏡","🌳","🚨","💧","🐔","🚰","⚡","🐕","💰","📦","📝","✅","🔎","🌦️","📊","📷","☁️","📒")[index]'
if old_icons in s: s=s.replace(old_icons,new_icons,1)
elif base_icons in s: s=s.replace(base_icons,new_icons,1)
elif new_icons not in s: raise SystemExit("Navigation icons not found in recovered source")
import re
if "16 -> CloudAiScreen" not in s:
    pattern=r'(?m)^(\s*)else\s*->\s*TaskScreen\(tasks, dao, Modifier\.padding\(padding\)\)'
    def add_routes(m):
        i=m.group(1)
        return (i+"12 -> FarmOperationsScreen(Modifier.padding(padding))\n"+
                i+"13 -> FarmWeatherScreen(Modifier.padding(padding))\n"+
                i+"14 -> FarmDailyReportScreen(Modifier.padding(padding))\n"+
                i+"15 -> CameraModuleScreen(Modifier.padding(padding))\n"+
                i+"16 -> CloudAiScreen(Modifier.padding(padding))\n"+
                i+"17 -> FarmOperationsScreen(Modifier.padding(padding))\n"+
                i+"else -> TaskScreen(tasks, dao, Modifier.padding(padding))")
    s,n=re.subn(pattern,add_routes,s,count=1)
    if n!=1: raise SystemExit("Could not find TaskScreen fallback in recovered source")
main.write_text(s,encoding="utf-8")

cloud=r'''package com.smartfarm.ai
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
object CloudAiClient {
 private const val BASE_URL="https://smartfarmai-cloud-ai.cherifmerah22.workers.dev"
 suspend fun health():Boolean=withContext(Dispatchers.IO){try{val raw=request(BASE_URL+"/health",null);JSONObject(raw).optBoolean("ok",false)&&JSONObject(raw).optBoolean("configured",false)}catch(_:Exception){false}}
 suspend fun ask(message:String):String=withContext(Dispatchers.IO){
  val raw=request(BASE_URL+"/v1/chat",JSONObject().put("message",message).toString())
  JSONObject(raw).optString("reply").ifBlank{throw IllegalStateException("لم يرجع الخادم إجابة صالحة.")}
 }
 private fun request(address:String,body:String?):String {
  val c=URL(address).openConnection() as HttpURLConnection
  c.requestMethod=if(body==null)"GET" else "POST";c.connectTimeout=10000;c.readTimeout=60000
  c.setRequestProperty("Accept","application/json")
  if(body!=null){c.doOutput=true;c.setRequestProperty("Content-Type","application/json; charset=utf-8");c.outputStream.use{it.write(body.toByteArray(Charsets.UTF_8))}}
  return try{
   val code=c.responseCode;val stream=if(code in 200..299)c.inputStream else c.errorStream
   val text=stream?.bufferedReader()?.use{it.readText()}?:""
   if(code !in 200..299){val msg=try{JSONObject(text).optString("error")}catch(_:Exception){""};throw IllegalStateException(if(msg.isBlank())"خطأ من الخادم: HTTP "+code else msg)}
   text
  }finally{c.disconnect()}
 }
}
'''
p=app/"src/main/java/com/smartfarm/ai/CloudAiClient.kt";p.parent.mkdir(parents=True,exist_ok=True);p.write_text(cloud,encoding="utf-8")

cloud_ui=r'''
@Composable
private fun CloudAiScreen(modifier: Modifier = Modifier) {
 val context=androidx.compose.ui.platform.LocalContext.current
 var question by remember{mutableStateOf("")}
 var answer by remember{mutableStateOf("")}
 var status by remember{mutableStateOf("جارٍ فحص الاتصال بالمساعد السحابي…")}
 var cloudReady by remember{mutableStateOf(false)}
 var busy by remember{mutableStateOf(false)}
 val scope=rememberCoroutineScope()
 LaunchedEffect(Unit) {
  cloudReady=CloudAiClient.health()
  status=if(cloudReady)"المساعد السحابي متصل." else "المساعد السحابي غير متاح حالياً؛ تحقق من الإنترنت."
 }
 Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)) {
  Card(Modifier.fillMaxWidth(),colors=androidx.compose.material3.CardDefaults.cardColors(containerColor=androidx.compose.ui.graphics.Color(0xFF145B3A))) {
   Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(6.dp)) {
    Text("🤖 مساعد مزرعة جميلة وذكية",color=androidx.compose.ui.graphics.Color.White,style=MaterialTheme.typography.titleLarge)
    Text("مساعد سحابي عبر الإنترنت. الدردشة المحلية غير مفعّلة.",color=androidx.compose.ui.graphics.Color.White)
   }
  }
  Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(5.dp)) {
   Text(if(cloudReady)"☁️ المساعد السحابي متصل" else "☁️ المساعد السحابي غير متاح",style=MaterialTheme.typography.titleMedium)
   Text("تعمل الدردشة عند توفر الإنترنت.",style=MaterialTheme.typography.bodyMedium)
   Text(status,style=MaterialTheme.typography.bodySmall)
   OutlinedButton(onClick={scope.launch{cloudReady=CloudAiClient.health();status=if(cloudReady)"تم الاتصال بالخادم." else "تعذر الاتصال؛ تحقق من الإنترنت."}},enabled=!busy,modifier=Modifier.fillMaxWidth()){Text("إعادة فحص الاتصال")}
  }}
  OutlinedTextField(question,{question=it},modifier=Modifier.fillMaxWidth(),label={Text("اكتب سؤالك أو تحدث بالإملاء")},minLines=3)
  Button(onClick={
   val q=question.trim()
   if(q.isNotEmpty()){
    busy=true;answer=""
    scope.launch {
     val farmContext=withContext(Dispatchers.IO){FarmJournal.load(context).take(30).joinToString("\n"){entry ->
      val date=java.text.DateFormat.getDateTimeInstance().format(java.util.Date(entry.created))
      "- [$date] ${entry.category}: ${entry.details} ${entry.value} ${entry.unit}".trim()
     }}
     val prompt="أنت مساعد عام وخبير مزرعة. أجب بالعربية الواضحة أو الدارجة الجزائرية عند الطلب. لا تخترع قياسات ولا تعتبر السجل اليدوي قياساً آلياً، ولا تتحكم مادياً بالمعدات.\n\nآخر سجلات المزرعة اليدوية:\n"+farmContext+"\n\nسؤال المستخدم: "+q
     try {
      if(!cloudReady) cloudReady=CloudAiClient.health()
      if(cloudReady) { answer=CloudAiClient.ask(prompt);status="أُجيب عن سؤالك عبر المساعد السحابي." }
      else throw IllegalStateException("السحابي غير متصل")
     } catch(e:Exception) {
      status="تعذر الحصول على إجابة سحابية: "+(e.message?:"تحقق من الإنترنت ثم أعد المحاولة.")
     }
     busy=false
    }
   }
  },enabled=!busy&&question.isNotBlank(),modifier=Modifier.fillMaxWidth()) { Text(if(busy)"جارٍ التفكير…" else "إرسال السؤال") }
  if(answer.isNotBlank()) Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) { Text("الإجابة",style=MaterialTheme.typography.titleMedium);Text(answer) } }
 }
}
'''
if "private fun CloudAiScreen(" not in main.read_text(encoding="utf-8"):main.write_text(main.read_text(encoding="utf-8")+"\n"+cloud_ui,encoding="utf-8")

journal=r'''package com.smartfarm.ai
import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
data class FarmJournalEntry(val id:String,val category:String,val details:String,val value:String,val unit:String,val created:Long)
object FarmJournal {
 private const val PREFS="farm_journal";private const val KEY="entries"
 fun load(context:Context):List<FarmJournalEntry>{
  val a=JSONArray(context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).getString(KEY,"[]"))
  return (0 until a.length()).map{val o=a.getJSONObject(it);FarmJournalEntry(o.optString("id"),o.optString("category"),o.optString("details"),o.optString("value"),o.optString("unit"),o.optLong("created"))}.sortedByDescending{it.created}
 }
 fun add(context:Context,category:String,details:String,value:String,unit:String){
  val items=load(context).toMutableList();items.add(0,FarmJournalEntry(java.util.UUID.randomUUID().toString(),category,details,value,unit,System.currentTimeMillis()))
  val a=JSONArray();items.take(500).forEach{a.put(JSONObject().put("id",it.id).put("category",it.category).put("details",it.details).put("value",it.value).put("unit",it.unit).put("created",it.created))}
  context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).edit().putString(KEY,a.toString()).apply()
 }
 fun delete(context:Context,id:String){
  val a=JSONArray();load(context).filterNot{it.id==id}.forEach{a.put(JSONObject().put("id",it.id).put("category",it.category).put("details",it.details).put("value",it.value).put("unit",it.unit).put("created",it.created))}
  context.getSharedPreferences(PREFS,Context.MODE_PRIVATE).edit().putString(KEY,a.toString()).apply()
 }
}
'''
p=app/"src/main/java/com/smartfarm/ai/FarmJournal.kt";p.write_text(journal,encoding="utf-8")
ops=r'''
@Composable
private fun FarmOperationsScreen(modifier: Modifier = Modifier) {
 val context=androidx.compose.ui.platform.LocalContext.current
 val categories=listOf("الأشجار والبستان","السقي والصمامات","الدجاج والبيض","الكلاب والحراسة","الكهرباء والمضخة","المصاريف","المداخيل والمبيعات","المخزون")
 var category by remember{mutableStateOf(categories[0])};var details by remember{mutableStateOf("")}
 var value by remember{mutableStateOf("")};var unit by remember{mutableStateOf("")}
 var entries by remember{mutableStateOf(FarmJournal.load(context))};var expanded by remember{mutableStateOf(false)}
 Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
  Text("سجل المزرعة والمتابعة",style=MaterialTheme.typography.headlineSmall)
  Text("سجّل الملاحظات والقراءات والأعمال يدوياً. لا تُعرض أي قيمة على أنها قياس آلي ما لم تدخلها بنفسك.",style=MaterialTheme.typography.bodySmall)
  Box{OutlinedButton(onClick={expanded=true},modifier=Modifier.fillMaxWidth()){Text(category)}
   DropdownMenu(expanded=expanded,onDismissRequest={expanded=false}){categories.forEach{item->DropdownMenuItem(text={Text(item)},onClick={category=item;expanded=false})}}}
  OutlinedTextField(details,{details=it},modifier=Modifier.fillMaxWidth(),label={Text("التفاصيل أو الملاحظة")},minLines=2)
  OutlinedTextField(value,{value=it},modifier=Modifier.fillMaxWidth(),label={Text("قيمة رقمية اختيارية")},singleLine=true)
  OutlinedTextField(unit,{unit=it},modifier=Modifier.fillMaxWidth(),label={Text("الوحدة (لتر، كغ، بيضة، فولت، أمبير، دج...)")},singleLine=true)
  Button(onClick={if(details.isNotBlank()||value.isNotBlank()){FarmJournal.add(context,category,details.trim(),value.trim(),unit.trim());entries=FarmJournal.load(context);details="";value="";unit=""}},
   enabled=details.isNotBlank()||value.isNotBlank(),modifier=Modifier.fillMaxWidth()){Text("حفظ السجل")}
  Text("السجلات الأخيرة ("+entries.size+")",style=MaterialTheme.typography.titleLarge)
  entries.take(100).forEach{entry->Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(4.dp)){
   Text(entry.category,style=MaterialTheme.typography.titleMedium)
   if(entry.details.isNotBlank())Text(entry.details)
   if(entry.value.isNotBlank())Text("القيمة: "+entry.value+" "+entry.unit)
   Text(java.text.DateFormat.getDateTimeInstance().format(java.util.Date(entry.created)),style=MaterialTheme.typography.bodySmall)
   OutlinedButton(onClick={FarmJournal.delete(context,entry.id);entries=FarmJournal.load(context)},modifier=Modifier.fillMaxWidth()){Text("حذف السجل")}
  }}}
 }
}
'''
if "private fun FarmOperationsScreen(" not in main.read_text(encoding="utf-8"):main.write_text(main.read_text(encoding="utf-8")+"\n"+ops,encoding="utf-8")

report=r'''
@Composable
private fun FarmDailyReportScreen(modifier: Modifier = Modifier) {
 val context=androidx.compose.ui.platform.LocalContext.current
 var entries by remember { mutableStateOf(FarmJournal.load(context)) }
 val now=System.currentTimeMillis()
 val today=entries.filter { it.created >= now-86400000L }
 val expenses=today.filter { it.category=="المصاريف" }.sumOf { it.value.replace(",","." ).toDoubleOrNull() ?: 0.0 }
 val income=today.filter { it.category=="المداخيل والمبيعات" }.sumOf { it.value.replace(",","." ).toDoubleOrNull() ?: 0.0 }
 val fmt=java.text.NumberFormat.getNumberInstance(java.util.Locale("ar","DZ"))
 Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement=Arrangement.spacedBy(10.dp)) {
  Text("التقرير اليومي",style=MaterialTheme.typography.headlineSmall)
  Text("ملخص آخر 24 ساعة اعتماداً على الإدخالات اليدوية.")
  OutlinedButton(onClick={entries=FarmJournal.load(context)},modifier=Modifier.fillMaxWidth()){Text("تحديث التقرير")}
  Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(5.dp)){
   Text("عدد التسجيلات: "+today.size,style=MaterialTheme.typography.titleLarge)
   Text("المصاريف: "+fmt.format(expenses)+" دج")
   Text("المداخيل: "+fmt.format(income)+" دج")
   Text("الصافي المسجل: "+fmt.format(income-expenses)+" دج")
  }}
  listOf("الأشجار والبستان","السقي والصمامات","الدجاج والبيض","الكلاب والحراسة","الكهرباء والمضخة","المصاريف","المداخيل والمبيعات","المخزون").forEach { category ->
   Card(Modifier.fillMaxWidth()){Text(category+" — "+today.count { it.category==category }+" تسجيل",Modifier.padding(12.dp))}
  }
  if(today.isEmpty()) Text("لا توجد تسجيلات خلال آخر 24 ساعة.")
  today.forEach { entry -> Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp)){
   Text(entry.category,style=MaterialTheme.typography.titleMedium)
   if(entry.details.isNotBlank()) Text(entry.details)
   if(entry.value.isNotBlank()) Text(entry.value+" "+entry.unit)
   Text(java.text.DateFormat.getDateTimeInstance().format(java.util.Date(entry.created)),style=MaterialTheme.typography.bodySmall)
  }}}
  Text("التقرير يعتمد على ما أدخلته يدوياً فقط؛ لا يمثل قياسات حساسات أو كشفاً آلياً.",style=MaterialTheme.typography.bodySmall)
 }
}
'''
if "private fun FarmDailyReportScreen(" not in main.read_text(encoding="utf-8"):
 main.write_text(main.read_text(encoding="utf-8")+"\n"+report,encoding="utf-8")

print("Cloud AI client and farm journal screens added.")

# Add a weather screen using the fixed farm coordinates and conservative advisory rules.
weather_ui = r"""
@Composable
private fun FarmWeatherScreen(modifier: Modifier = Modifier) {
    var weather by remember { mutableStateOf<FarmWeather?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(true) }
    val context = androidx.compose.ui.platform.LocalContext.current
    LaunchedEffect(Unit) {
        try {
            weather = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                WeatherService.load(context)
            }
        } catch (e: Exception) { error = e.message ?: "تعذر جلب الطقس" }
        loading = false
    }
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("طقس المزرعة", style = MaterialTheme.typography.headlineSmall)
        Text("الموقع الثابت: 35.798002, 5.912294")
        if (loading) CircularProgressIndicator()
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        weather?.let { w ->
            Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text(w.place, style = MaterialTheme.typography.titleLarge)
                Text("الحرارة: ${w.temp}°C")
                Text("الرطوبة: ${w.humidity}%")
                Text("الرياح: ${w.wind} كم/س")
                Text("الأمطار الحالية: ${w.rain} مم")
                Text("العظمى / الصغرى: ${w.high}° / ${w.low}°")
                Text(if (w.cached) "بيانات محفوظة من آخر تحديث" else "بيانات مباشرة")
            }}
            Text("التوصيات والتنبيهات", style = MaterialTheme.typography.titleLarge)
            FarmWeatherAdvisor.evaluate(w).forEach { advice ->
                Card(Modifier.fillMaxWidth()) { Column(Modifier.padding(12.dp)) {
                    Text("${advice.level} — ${advice.subject}", style = MaterialTheme.typography.titleMedium)
                    Text(advice.title)
                    Text(advice.details)
                }}
            }
            Text("توصيات إرشادية فقط؛ لا تتحكم بالمضخة أو الصمامات.", style = MaterialTheme.typography.bodySmall)
        }
    }
}
"""
if "private fun FarmWeatherScreen(" not in main.read_text(encoding="utf-8"):
    main.write_text(main.read_text(encoding="utf-8") + "\n" + weather_ui, encoding="utf-8")

camera_ui = r"""
@Composable
private fun CameraModuleScreen(modifier: Modifier = Modifier) {
    val context = androidx.compose.ui.platform.LocalContext.current
    Column(modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("كاميرات المزرعة", style = MaterialTheme.typography.headlineSmall)
        Text("يمكن إضافة الكاميرا يدوياً واختبار الوصول إلى منفذها. اختبار الشبكة لا يثبت نجاح بث الفيديو.")
        Button(onClick = {
            context.startActivity(android.content.Intent(context, CameraConfigActivity::class.java))
        }, modifier = Modifier.fillMaxWidth()) { Text("إضافة أو إعداد كاميرا") }
    }
}
"""
if "private fun CameraModuleScreen(" not in main.read_text(encoding="utf-8"):
    main.write_text(main.read_text(encoding="utf-8") + "\n" + camera_ui, encoding="utf-8")

manifest=app/"src/main/AndroidManifest.xml"
m=manifest.read_text(encoding="utf-8")
for permission in ("android.permission.INTERNET","android.permission.ACCESS_NETWORK_STATE"):
    if permission not in m:
        m=m.replace("<application", '<uses-permission android:name="'+permission+'" />\n    <application',1)
manifest.write_text(m,encoding="utf-8")
