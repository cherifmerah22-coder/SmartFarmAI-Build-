#!/usr/bin/env python3
from pathlib import Path
import re

app=Path("SmartFarmAI/app")
main=app/"src/main/java/com/smartfarm/ai/MainActivity.kt"
auth=app/"src/main/java/com/smartfarm/ai/AccountAuth.kt"
gradle=app/"build.gradle.kts"
manifest=app/"src/main/AndroidManifest.xml"
for p in (main,auth,gradle,manifest):
    if not p.is_file(): raise SystemExit("Required Android account integration file missing: "+str(p))

g=gradle.read_text(encoding="utf-8")
if "buildConfig = true" not in g:
    g,n=re.subn(r'buildFeatures\s*\{\s*compose\s*=\s*true\s*\}',
        'buildFeatures { compose = true; buildConfig = true }',g,count=1)
    if n!=1: raise SystemExit("Could not enable BuildConfig")
if 'buildConfigField("String", "SUPABASE_URL"' not in g:
    g=g.replace("android {\n",'''android {
    val supabaseUrlValue = System.getenv("SUPABASE_URL") ?: ""
    val supabaseAnonValue = System.getenv("SUPABASE_ANON_KEY") ?: ""
''',1)
    marker="    defaultConfig {\n"
    if marker not in g: raise SystemExit("Could not locate defaultConfig")
    g=g.replace(marker,marker+'''        buildConfigField("String", "SUPABASE_URL", "\\"$supabaseUrlValue\\"")
        buildConfigField("String", "SUPABASE_ANON_KEY", "\\"$supabaseAnonValue\\"")
''',1)
gradle.write_text(g,encoding="utf-8")

m=manifest.read_text(encoding="utf-8")
if "android.permission.INTERNET" not in m:
    m=m.replace('<manifest xmlns:android="http://schemas.android.com/apk/res/android">',
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n    <uses-permission android:name="android.permission.INTERNET" />',1)
manifest.write_text(m,encoding="utf-8")

s=main.read_text(encoding="utf-8")
if "18 -> AccountScreen" not in s:
    s,n=re.subn(r'(?m)^(\s*)else\s*->\s*(?:FarmOperationsScreen|TaskScreen)\([^\n]*\)',
        r'\g<1>18 -> AccountScreen(Modifier.padding(padding))\n\g<1>else -> FarmOperationsScreen(Modifier.padding(padding))',s,count=1)
    if n!=1: raise SystemExit("Could not insert account destination")
anchor='DashboardTile("📒", "سجل المزرعة", "العمليات والملاحظات", paleBlue, 17, onNavigate, Modifier.weight(1f))'
if anchor not in s: raise SystemExit("Could not locate dashboard journal tile")
if 'DashboardTile("👤", "الحساب والمزامنة"' not in s:
    account_row='''        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("👤", "الحساب والمزامنة", "دخول اختياري وربط الأجهزة", paleGreen, 18, onNavigate, Modifier.weight(1f))
        }
'''
    disclaimer='        Text("البيانات غير المقاسة'
    if disclaimer not in s: raise SystemExit("Could not locate dashboard disclaimer for account tile placement")
    s=s.replace(disclaimer,account_row+disclaimer,1)
main.write_text(s,encoding="utf-8")

# Account sessions are optional, but Supabase requests require internet permission.
if "INTERNET" not in manifest.read_text(encoding="utf-8"): raise SystemExit("INTERNET permission missing")
if "BuildConfig.SUPABASE_ANON_KEY" not in auth.read_text(encoding="utf-8"): raise SystemExit("Supabase auth source is incomplete")
auth_source=auth.read_text(encoding="utf-8")
if "AndroidKeyStore" not in auth_source: raise SystemExit("Encrypted session storage missing")
if 'grant_type=refresh_token' not in auth_source or 'SupabaseEmailAuth.refresh(current)' not in auth_source:
    raise SystemExit("Automatic Supabase session refresh is missing")
print("Optional email account destination, INTERNET permission, optional Supabase BuildConfig, encrypted Android Keystore session and refresh flow verified.")
