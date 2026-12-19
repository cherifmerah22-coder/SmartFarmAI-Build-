#!/usr/bin/env python3
from pathlib import Path
import sys
base=Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai")
main=(base/"MainActivity.kt").read_text(encoding="utf-8")
client=(base/"CloudAiClient.kt").read_text(encoding="utf-8")
checks={
 "camera screen offers saved snapshot selection":"rememberLauncherForActivityResult" in main and "اختيار صورة كاميرا وتحليلها" in main,
 "image is resized and compressed before upload":"Bitmap.createScaledBitmap" in main and "Bitmap.CompressFormat.JPEG" in main,
 "cloud vision endpoint is called":"BASE_URL+\"/v1/vision\"" in client and "analyzeImage(dataUri" in main,
 "UI clearly distinguishes manual snapshot from live camera":"لا تسحب البث المباشر أو الصور تلقائياً" in main,
 "AI result explains limits and confidence":"درجة الثقة" in main,
}
for name,ok in checks.items(): print(("PASS " if ok else "FAIL ")+name)
if not all(checks.values()): sys.exit("Camera image analysis verification failed.")
