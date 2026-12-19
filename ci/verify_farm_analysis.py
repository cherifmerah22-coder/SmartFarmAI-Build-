#!/usr/bin/env python3
from pathlib import Path
import sys
base=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai")
main=(base/"MainActivity.kt").read_text(encoding="utf-8")
engine=(base/"FarmAnalysisEngine.kt").read_text(encoding="utf-8")
checks={
"analysis navigation opens a real screen":"12 -> FarmAnalysisScreen(Modifier.padding(padding))" in main,
"offline analysis engine exists":"object FarmAnalysisEngine" in engine,
"weather alerts are reused locally":"FarmWeatherAdvisor.evaluate(weather)" in engine,
"manual entries are distinguished from sensor readings":"ليست قياسات حساسات" in engine,
"farm context includes actual orchard inventory":"544 شجرة تفاح" in engine and "160 رمان قابسي" in engine,
"cloud analysis sends weather and journal context":"FarmAnalysisEngine.buildCloudContext" in main and "CloudAiClient.ask(prompt)" in main,
"camera AI is not falsely claimed":"لا تُرسل صور الكاميرات" in main and "لا يوجد حالياً تحليل آلي لصور الكاميرات" in main,
"physical equipment remains advisory only":"لا أوامر تشغيل للمضخة أو الصمامات أو الرش" in engine,
}
for name,ok in checks.items():print(("PASS " if ok else "FAIL ")+name)
failed=[name for name,ok in checks.items() if not ok]
if failed:sys.exit("Farm analysis verification failed: "+"; ".join(failed))
