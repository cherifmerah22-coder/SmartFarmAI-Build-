#!/usr/bin/env python3
from pathlib import Path
root=Path("SmartFarmAI")
main=root/"app/src/main/java/com/smartfarm/ai/MainActivity.kt"
base=root/"app/src/main/java/com/smartfarm/ai"
if not main.exists(): raise SystemExit("Recovered MainActivity.kt is missing")
s=main.read_text(encoding="utf-8")
old="12 -> FarmOperationsScreen(Modifier.padding(padding))"
new="12 -> FarmAnalysisScreen(Modifier.padding(padding))"
if old in s: s=s.replace(old,new,1)
elif new not in s: raise SystemExit("Analysis navigation route was not found")
for imp in ("import androidx.compose.foundation.verticalScroll","import androidx.compose.foundation.rememberScrollState","import kotlinx.coroutines.Dispatchers","import kotlinx.coroutines.withContext","import kotlinx.coroutines.launch"):
    if imp not in s: s=s.replace("package com.smartfarm.ai","package com.smartfarm.ai\n"+imp,1)
engine=r'''package com.smartfarm.ai
data class FarmInsight(val level:String,val title:String,val details:String,val source:String)
object FarmAnalysisEngine {
 fun evaluate(weather:FarmWeather?,entries:List<FarmJournalEntry>,now:Long=System.currentTimeMillis()):List<FarmInsight>{
  val out=mutableListOf<FarmInsight>()
  if(weather==null) out+=FarmInsight("معلومة ناقصة","بيانات الطقس غير متاحة","لا توجد قراءة مباشرة أو محفوظة؛ لا يمكن تقييم مخاطر الطقس الآن.","خدمة الطقس")
  else FarmWeatherAdvisor.evaluate(weather).forEach{a->out+=FarmInsight(a.level,a.title,a.subject+": "+a.details,if(weather.cached)"طقس محفوظ سابقاً" else "طقس مباشر")}
  val day=entries.filter{it.created in (now-86400000L)..now}
  val week=entries.filter{it.created in (now-7L*86400000L)..now}
  val categories=listOf("الأشجار والبستان","السقي والصمامات","الدجاج والبيض","الكلاب والحراسة","الكهرباء والمضخة","المخزون")
  categories.forEach{c->if(week.none{it.category==c})out+=FarmInsight("بيانات ناقصة","لا توجد متابعة حديثة: "+c,"لم يُسجل تحديث يدوي لهذا القسم خلال آخر 7 أيام. هذا لا يعني وجود عطل؛ البيانات غير متوفرة فقط.","سجل المزرعة اليدوي")}
  val latest=entries.maxOfOrNull{it.created}
  if(latest==null)out+=FarmInsight("ابدأ التسجيل","سجل المزرعة فارغ","أضف ملاحظات الأشجار والري والدجاج والخزان والكهرباء للمقارنة لاحقاً.","سجل المزرعة اليدوي")
  else if(now-latest>7L*86400000L)out+=FarmInsight("متابعة مطلوبة","السجل لم يُحدّث منذ أكثر من 7 أيام","حدّث الملاحظات قبل الاعتماد على تقرير الحالة.","سجل المزرعة اليدوي")
  out+=FarmInsight("ملخص","نشاط التسجيل خلال آخر 24 ساعة","عدد الإدخالات اليدوية: "+day.size+"؛ خلال آخر 7 أيام: "+week.size+". لا توجد قراءة حساسات ضمن هذه الأرقام.","سجل المزرعة اليدوي")
  return out
 }
 fun buildCloudContext(weather:FarmWeather?,entries:List<FarmJournalEntry>):String{
  val lines=mutableListOf<String>()
  lines+="ملف المزرعة: 1 هكتار؛ 544 شجرة تفاح Golden وGala Star، 160 رمان قابسي، 50 زيتون Arbequina، و6 إجاص؛ دجاج بلدي وكلاب حراسة."
  lines+="إحداثيات الطقس: 35.798002, 5.912294."
  if(weather==null)lines+="الطقس: لا توجد قراءة متاحة. لا تفترض قيماً."
  else lines+="الطقس "+(if(weather.cached)"محفوظ" else "مباشر")+": الحرارة "+weather.temp+"°C، الرطوبة "+weather.humidity+"%، الرياح "+weather.wind+" كم/س، المطر "+weather.rain+" مم، العظمى "+weather.high+"°C، الصغرى "+weather.low+"°C."
  lines+="السجلات التالية أدخلها المستخدم يدوياً وليست قياسات حساسات:"
  entries.take(30).forEach{e->lines+="- ["+java.text.DateFormat.getDateTimeInstance().format(java.util.Date(e.created))+"] "+e.category+": "+e.details+"؛ القيمة="+e.value+" "+e.unit}
  lines+="قيود السلامة: لا أوامر تشغيل للمضخة أو الصمامات أو الرش. لا تشخيص مرض دون فحص مناسب. اذكر البيانات الناقصة وافصل الحقيقة عن الاحتمال."
  return lines.joinToString("\n")
 }
}
'''
(base/"FarmAnalysisEngine.kt").write_text(engine,encoding="utf-8")
screen=r'''
@Composable
private fun FarmAnalysisScreen(modifier:Modifier=Modifier){
 val context=androidx.compose.ui.platform.LocalContext.current
 val scope=rememberCoroutineScope()
 var weather by remember{mutableStateOf<FarmWeather?>(null)}
 var entries by remember{mutableStateOf(FarmJournal.load(context))}
 var insights by remember{mutableStateOf<List<FarmInsight>>(emptyList())}
 var cloudAnswer by remember{mutableStateOf("")}
 var status by remember{mutableStateOf("جارٍ جمع البيانات المتاحة…")}
 var loading by remember{mutableStateOf(false)}
 fun refreshLocal(){loading=true;scope.launch{
  entries=withContext(Dispatchers.IO){FarmJournal.load(context)}
  weather=try{withContext(Dispatchers.IO){WeatherService.load(context)}}catch(_:Exception){null}
  insights=FarmAnalysisEngine.evaluate(weather,entries)
  status=if(weather==null)"اكتمل التحليل المحلي، لكن الطقس غير متاح." else "اكتمل التحليل المحلي. مصدر الطقس: "+(if(weather!!.cached)"آخر قراءة محفوظة" else "قراءة مباشرة")
  loading=false
 }}
 LaunchedEffect(Unit){refreshLocal()}
 Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
  Text("التحليل الذكي للمزرعة",style=MaterialTheme.typography.headlineSmall)
  Text("تحليل محلي دون نموذج AI أو إنترنت باستخدام قواعد واضحة، مع خيار تحليل أعمق عبر المساعد السحابي.")
  OutlinedButton(onClick={refreshLocal()},enabled=!loading,modifier=Modifier.fillMaxWidth()){Text(if(loading)"جارٍ تحديث التحليل…" else "تحديث التحليل المحلي")}
  Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(5.dp)){
   Text("مصادر البيانات",style=MaterialTheme.typography.titleMedium)
   Text("الطقس: "+(weather?.let{if(it.cached)"آخر قراءة محفوظة" else "قراءة مباشرة"}?:"غير متاح"))
   Text("السجلات اليدوية: "+entries.size)
   Text("إدخالات آخر 24 ساعة: "+entries.count{it.created>=System.currentTimeMillis()-86400000L})
   Text(status,style=MaterialTheme.typography.bodySmall)
  }}
  Text("نتائج التحليل المحلي",style=MaterialTheme.typography.titleLarge)
  if(insights.isEmpty()&&loading)CircularProgressIndicator()
  insights.forEach{item->Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp),verticalArrangement=Arrangement.spacedBy(4.dp)){
   Text(item.level+" • "+item.title,style=MaterialTheme.typography.titleMedium)
   Text(item.details)
   Text("المصدر: "+item.source,style=MaterialTheme.typography.bodySmall)
  }}}
  Text("تحليل أعمق بالذكاء الاصطناعي السحابي",style=MaterialTheme.typography.titleLarge)
  Text("يرسل بيانات الطقس والسجل اليدوي إلى المساعد السحابي. لا تُرسل صور الكاميرات في هذه المرحلة.",style=MaterialTheme.typography.bodySmall)
  Button(onClick={loading=true;cloudAnswer="";scope.launch{
   try{
    val w=weather?:try{withContext(Dispatchers.IO){WeatherService.load(context)}}catch(_:Exception){null}
    val records=withContext(Dispatchers.IO){FarmJournal.load(context)}
    val prompt=FarmAnalysisEngine.buildCloudContext(w,records)+"\n\nحلّل وضع المزرعة اعتماداً على البيانات المرفقة فقط. أعطني المخاطر الحالية، البيانات الناقصة، توصيات آمنة لكل قسم، وما يجب مراقبته غداً. لا تخترع قراءات ولا تعتبر السجل اليدوي حساساً."
    cloudAnswer=CloudAiClient.ask(prompt);status="وصل تحليل من المساعد السحابي."
   }catch(e:Exception){status="تعذر التحليل السحابي: "+(e.message?:"تحقق من الإنترنت والحصة المجانية.")}
   loading=false
  }},enabled=!loading,modifier=Modifier.fillMaxWidth()){Text(if(loading)"جارٍ التحليل…" else "حلّل بيانات المزرعة بالذكاء الاصطناعي")}
  if(cloudAnswer.isNotBlank())Card(Modifier.fillMaxWidth()){Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){Text("نتيجة التحليل السحابي",style=MaterialTheme.typography.titleMedium);Text(cloudAnswer)}}
  Text("لا يوجد حالياً تحليل آلي لصور الكاميرات أو قراءات حساسات فعلية. المحرك لا يتحكم بالمضخة أو الصمامات أو الرش.",style=MaterialTheme.typography.bodySmall)
 }
}
'''
if "private fun FarmAnalysisScreen(" not in s:s+="\n"+screen
main.write_text(s,encoding="utf-8")
print("Farm analysis engine and screen integrated.")
