#!/usr/bin/env python3
"""Fail the Android build if the generated camera enrollment safety gates regress."""
from pathlib import Path
import sys

main = Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/MainActivity.kt")
if not main.is_file():
    sys.exit("Camera safety check: MainActivity.kt is missing")
source = main.read_text(encoding="utf-8")

required = {
    "encrypted camera credential storage": "EncryptedSharedPreferences.create",
    "masked password field": "PasswordVisualTransformation()",
    "network reachability test": "java.net.Socket().use",
    "host must match last test": "testedHost != host.trim()",
    "port must match last test": "testedPort != p",
    "RTSP path must match last test": "testedPath != rtspPath.trim()",
    "protocol must match last test": "testedProtocol != protocol.trim().uppercase()",
    "username must match last test": "testedUsername != username",
    "password must match last test": "testedPassword != password",
    "saved camera remains inactive until stream verification": "username, password, false)",
}
missing = [label for label, token in required.items() if token not in source]
if missing:
    sys.exit("Camera safety regression; missing: " + ", ".join(missing))

if "تم الوصول إلى المنفذ" not in source or "لا يؤكد صحة بيانات الدخول أو توافق البث" not in source:
    sys.exit("Camera UI must clearly distinguish TCP reachability from verified video streaming")

print("Camera safety checks passed:")
for label in required:
    print(" - " + label)
