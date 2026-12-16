#!/usr/bin/env python3
"""Verify encrypted manual camera enrollment and honest status messaging."""
from pathlib import Path
import sys

camera = Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/CameraConfigActivity.kt")
if not camera.is_file():
    sys.exit("Camera safety check: CameraConfigActivity.kt is missing")
source = camera.read_text(encoding="utf-8")
required = {
    "encrypted credential storage": "EncryptedSharedPreferences.create",
    "password field is masked": "inputType = 129",
    "network reachability uses a bounded TCP connection": "InetSocketAddress(address, p), 5000",
    "save requires a successful prior test": "!lastTestSucceeded",
    "tested host must match current host": "lastTestHost != currentHost",
    "tested port must match current port": "lastTestPort != currentPort",
    "credentials are stored encrypted": "securePrefs()",
    "newly saved camera remains disabled": 'put("enabled", false)',
    "camera is explicitly not activated before stream verification": "الكاميرا غير مفعّلة حتى التحقق من البث",
}
missing = [label for label, token in required.items() if token not in source]
if missing:
    sys.exit("Camera safety regression; missing: " + ", ".join(missing))
if "لا يثبت توافق بث الفيديو" not in source and "لا يؤكد توافق بث الفيديو" not in source:
    sys.exit("Camera UI must distinguish network reachability from verified video")
print("Camera enrollment safety checks passed:")
for label in required:
    print(" - " + label)
