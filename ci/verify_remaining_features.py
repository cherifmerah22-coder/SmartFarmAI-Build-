#!/usr/bin/env python3
from pathlib import Path
import sys

base=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai")
main=(base/"MainActivity.kt").read_text(encoding="utf-8")
cloud=(base/"CloudAiClient.kt").read_text(encoding="utf-8")
journal=(base/"FarmJournal.kt").read_text(encoding="utf-8")
checks={
 "modern dashboard is installed as home":"0 -> ModernFarmDashboard(dao, { tab = it }, Modifier.padding(padding))" in main,
 "modern farm color theme is applied globally":"darkColorScheme(" in main and "0xFF002B18" in main and "0xFF00D66B" in main and "0xFF38BDF8" in main,
 "dashboard uses farm branding and colorful section icons":"مزرعة جميلة وذكية" in main and all(x in main for x in ["🌳","💧","🐔","🐕","📷","⚡","🌦️"]),
 "old bottom navigation removed":"bottomBar =" not in main,
 "cloud AI screen wired into navigation":"16 -> CloudAiScreen" in main,
 "farm journal screen wired into navigation":"17 -> FarmOperationsScreen" in main,
 "cloud endpoint is fixed and requires no user URL or token":"BASE_URL" in cloud and "https://smartfarmai-cloud-ai.cherifmerah22.workers.dev" in cloud and "OutlinedTextField(endpoint" not in main and "OutlinedTextField(token" not in main,
 "cloud URL is fixed to HTTPS":"https://smartfarmai-cloud-ai.cherifmerah22.workers.dev" in cloud,
 "cloud API key not embedded in Android client":"OPENAI_API_KEY" not in cloud,
 "local AI chat is removed from the app screen":"LocalFarmAi.prepare(context)" not in main and "LocalFarmAi.ask(prompt)" not in main,
 "cloud AI screen sends questions to the cloud client":"CloudAiClient.ask(prompt)" in main and "المساعد السحابي" in main,
 "farm journal persists entries":"putString(KEY,a.toString())" in journal,
 "farm journal has a bounded history":"items.take(500)" in journal,
 "cloud AI receives recent farm journal context":"FarmJournal.load(context).take(30)" in main and "آخر سجلات المزرعة اليدوية" in main,
 "daily report is wired into navigation":"14 -> FarmDailyReportScreen" in main,
 "daily report summarizes the last 24 hours":"private fun FarmDailyReportScreen" in main and "now-86400000L" in main,
 "daily report is explicitly manual-data based":"لا يمثل قياسات حساسات أو كشفاً آلياً" in main,
 "farm journal covers real farm modules":all(x in main for x in ["الأشجار والبستان","السقي والصمامات","الدجاج والبيض","الكلاب والحراسة","الكهرباء والمضخة","المصاريف","المداخيل والمبيعات","المخزون"]),
 "farm weather screen uses fixed-location service":"FarmWeatherScreen" in main and "WeatherService.load(context)" in main,
 "camera setup opens dedicated secure enrollment activity":"CameraConfigActivity::class.java" in main,
 "camera enrollment form is reachable from dashboard":"CameraConfigActivity::class.java" in main,
}
failed=[name for name,ok in checks.items() if not ok]
for name,ok in checks.items():print(("PASS " if ok else "FAIL ")+name)
if failed:sys.exit("Remaining feature verification failed.")
