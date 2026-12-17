#!/usr/bin/env python3
from pathlib import Path
import re

root = Path("SmartFarmAI/app/src/main")
main = root / "java/com/smartfarm/ai/MainActivity.kt"
source = main.read_text(encoding="utf-8")

# Apply the requested dark forest-green theme consistently at the application root.
if "import androidx.compose.material3.darkColorScheme" not in source:
    source = source.replace("package com.smartfarm.ai", "package com.smartfarm.ai\nimport androidx.compose.material3.darkColorScheme", 1)
if "import androidx.compose.foundation.clickable" not in source:
    source = source.replace("import androidx.compose.foundation.layout.*", "import androidx.compose.foundation.layout.*\nimport androidx.compose.foundation.clickable", 1)
if "import androidx.compose.ui.semantics.semantics\nimport androidx.compose.ui.semantics.contentDescription" not in source:
    source = source.replace("import androidx.compose.foundation.clickable", "import androidx.compose.foundation.clickable\nimport androidx.compose.ui.semantics.semantics\nimport androidx.compose.ui.semantics.contentDescription", 1)

theme = """MaterialTheme(colorScheme = darkColorScheme(
            primary = androidx.compose.ui.graphics.Color(0xFF00D66B),
            onPrimary = androidx.compose.ui.graphics.Color.White,
            secondary = androidx.compose.ui.graphics.Color(0xFF38BDF8),
            tertiary = androidx.compose.ui.graphics.Color(0xFF8BCFAD),
            background = androidx.compose.ui.graphics.Color(0xFF002B18),
            surface = androidx.compose.ui.graphics.Color(0xFF073B28),
            surfaceVariant = androidx.compose.ui.graphics.Color(0xFF10543A),
            error = androidx.compose.ui.graphics.Color(0xFFFF4545)
        )) {"""
if "MaterialTheme {" in source:
    source = source.replace("MaterialTheme {", theme, 1)
elif "darkColorScheme(" not in source:
    raise SystemExit("Could not locate the root MaterialTheme")

# Replace only the old horizontal bottom navigation strip. The individual
# destination screens and their database bindings remain untouched.
# Remove the bottom navigation property immediately before the Scaffold content lambda.
source, bottom_count = re.subn(
    r'(?s)\n        bottomBar\s*=\s*\{.*?\n    \) \{ padding ->',
    '\n    ) { padding ->',
    source,
    count=1,
)
if bottom_count != 1:
    raise SystemExit("Could not locate bottom navigation property and Scaffold boundary")

# Update the top bar to provide a consistent way back from every module.
source = source.replace('topBar = { TopAppBar(title = { Text("Smart Farm AI") }) },',
'''topBar = { TopAppBar(
            title = { Text(if (tab == 0) "مزرعة جميلة وذكية" else "أقسام المزرعة") },
            navigationIcon = {
                if (tab != 0) IconButton(onClick = { tab = 0 }) {
                    Icon(Icons.Filled.Home, contentDescription = "الرئيسية")
                }
            }
        ) },''', 1)

# Route the home destination to the redesigned interactive dashboard.
source, route_count = re.subn(
    r'(?m)^(\s*)0\s*->\s*[^\n]+',
    lambda m: m.group(1) + '0 -> ModernFarmDashboard(dao, { tab = it }, Modifier.padding(padding))',
    source,
    count=1,
)
if route_count != 1:
    raise SystemExit("Could not find the home destination in FarmApp")

# Remove a previous copy of this dashboard before appending the updated one.
marker = "@Composable\nprivate fun ModernFarmDashboard("
start = source.find(marker)
if start >= 0:
    source = source[:start].rstrip() + "\n"

source += r'''
@Composable
private fun ModernFarmDashboard(
    dao: FarmDao,
    onNavigate: (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    val trees by dao.observeTrees().collectAsState(initial = emptyList())
    val issues by dao.observeIssues().collectAsState(initial = emptyList())
    val openIssues = issues.count { it.status == "مفتوحة" }
    val paleGreen = androidx.compose.ui.graphics.Color(0xFF075B35)
    val paleBlue = androidx.compose.ui.graphics.Color(0xFF123F55)
    val paleMint = androidx.compose.ui.graphics.Color(0xFF0A4931)
    val paleSky = androidx.compose.ui.graphics.Color(0xFF164B63)

    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState())
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Card(
            Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(containerColor = androidx.compose.ui.graphics.Color(0xFF075B35)),
            elevation = CardDefaults.cardElevation(defaultElevation = 8.dp)
        ) {
            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                Text("🌿 مزرعة جميلة وذكية", color = androidx.compose.ui.graphics.Color.White,
                    style = MaterialTheme.typography.headlineSmall)
                Text("كل المزرعة في مكان واحد", color = androidx.compose.ui.graphics.Color(0xFFB8F3D2),
                    style = MaterialTheme.typography.titleMedium)
                Text("تابع البستان والمياه والحيوانات والطاقة وسجلات العمل بسهولة.",
                    color = androidx.compose.ui.graphics.Color.White,
                    style = MaterialTheme.typography.bodyMedium)
            }
        }

        Text("ملخص المزرعة", style = MaterialTheme.typography.titleLarge,
            color = androidx.compose.ui.graphics.Color(0xFFFFFFFF))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardMetric("🌳", "الأشجار المسجلة", trees.size.toString(), paleGreen, Modifier.weight(1f))
            DashboardMetric("🔔", "المشكلات المفتوحة", openIssues.toString(), paleBlue, Modifier.weight(1f))
        }

        Text("أقسام المزرعة", style = MaterialTheme.typography.titleLarge,
            color = androidx.compose.ui.graphics.Color(0xFFFFFFFF))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("🔎", "تحليل وتنبيهات المزرعة", "التقارير والإرشادات", paleGreen, 14, onNavigate, Modifier.weight(1f))
            DashboardTile("☁️", "المساعد السحابي", "محادثة الذكاء الاصطناعي", paleBlue, 16, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("🍎", "البستان والأشجار", "سجل الأشجار ومتابعتها", paleGreen, 1, onNavigate, Modifier.weight(1f))
            DashboardTile("⚠️", "المشكلات", "الملاحظات والتنبيهات", paleBlue, 2, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("💧", "السقي", "سجل عمليات الري", paleBlue, 3, onNavigate, Modifier.weight(1f))
            DashboardTile("🐔", "الدواجن", "سجلات القطيع", paleGreen, 4, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("🚰", "الخزان والمياه", "قراءات المياه", paleGreen, 5, onNavigate, Modifier.weight(1f))
            DashboardTile("⚡", "الكهرباء", "قراءات الجهد والتيار", paleBlue, 6, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("🐕", "الكلاب", "ملفات الرعاية والمتابعة", paleBlue, 7, onNavigate, Modifier.weight(1f))
            DashboardTile("💰", "المالية", "المصاريف والإيرادات", paleGreen, 8, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("📦", "المخزون", "المواد والكميات", paleGreen, 9, onNavigate, Modifier.weight(1f))
            DashboardTile("📷", "ملاحظات الأشجار", "التوثيق والمتابعة", paleBlue, 10, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("✓", "المهام", "خطة العمل والمراجعة", paleBlue, 11, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("🌦️", "الطقس", "توقعات موقع المزرعة", paleBlue, 13, onNavigate, Modifier.weight(1f))
            DashboardTile("📊", "التقرير اليومي", "ملخص نشاط المزرعة", paleGreen, 14, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("📷", "الكاميرات", "إعدادات وربط الكاميرات", paleGreen, 15, onNavigate, Modifier.weight(1f))
            DashboardTile("☁️", "المساعد السحابي", "محادثة الذكاء الاصطناعي", paleBlue, 16, onNavigate, Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            DashboardTile("📒", "سجل المزرعة", "العمليات والملاحظات", paleBlue, 17, onNavigate, Modifier.weight(1f))
            Card(Modifier.weight(1f).fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = paleGreen),
                elevation = CardDefaults.cardElevation(defaultElevation = 5.dp)) {
                Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("🌱", style = MaterialTheme.typography.headlineMedium)
                    Text("متابعة المزرعة", style = MaterialTheme.typography.titleMedium)
                    Text("اختر أي قسم لفتحه", style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        Text("البيانات غير المقاسة لا تُعرض كأنها قياسات فعلية.",
            style = MaterialTheme.typography.bodySmall,
            color = androidx.compose.ui.graphics.Color(0xFFB8D8C5))
    }
}

@Composable
private fun DashboardMetric(
    icon: String, label: String, value: String,
    tint: androidx.compose.ui.graphics.Color, modifier: Modifier = Modifier
) {
    Card(modifier, colors = CardDefaults.cardColors(containerColor = tint),
        elevation = CardDefaults.cardElevation(defaultElevation = 7.dp)) {
        Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text(icon, style = MaterialTheme.typography.headlineMedium)
            Text(value, style = MaterialTheme.typography.headlineSmall,
                color = androidx.compose.ui.graphics.Color(0xFFFFFFFF))
            Text(label, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun DashboardTile(
    icon: String, title: String, detail: String,
    tint: androidx.compose.ui.graphics.Color, destination: Int,
    onNavigate: (Int) -> Unit, modifier: Modifier = Modifier
) {
    Card(
        modifier.fillMaxWidth().semantics(mergeDescendants = true) { contentDescription = title }.clickable { onNavigate(destination) },
        colors = CardDefaults.cardColors(containerColor = tint),
        elevation = CardDefaults.cardElevation(defaultElevation = 8.dp)
    ) {
        Column(Modifier.fillMaxWidth().padding(13.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Card(colors = CardDefaults.cardColors(containerColor = androidx.compose.ui.graphics.Color(0xFF164B63)),
                elevation = CardDefaults.cardElevation(defaultElevation = 5.dp)) {
                Box(Modifier.padding(horizontal = 11.dp, vertical = 7.dp)) {
                    Text(icon, style = MaterialTheme.typography.headlineMedium)
                }
            }
            Text(title, style = MaterialTheme.typography.titleMedium,
                color = androidx.compose.ui.graphics.Color(0xFFFFFFFF))
            Text(detail, style = MaterialTheme.typography.bodySmall)
            Text("فتح القسم  ›", style = MaterialTheme.typography.labelMedium,
                color = androidx.compose.ui.graphics.Color(0xFF38BDF8))
        }
    }
}
'''

# Create a native Android launcher icon resource, even when the source archive
# does not yet contain a res directory.
res = root / "res/drawable"
res.mkdir(parents=True, exist_ok=True)
icon = res / "ic_smartfarm_launcher.xml"
icon.write_text('''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
    <path android:fillColor="#002B18" android:pathData="M0,0h108v108h-108z"/>
    <path android:fillColor="#075B35" android:pathData="M54,12C33,12 16,29 16,50c0,22 17,39 38,39s38,-17 38,-39C92,29 75,12 54,12z"/>
    <path android:fillColor="#38BDF8" android:pathData="M54,24c-12,8 -19,18 -19,29 0,10 8,17 19,17s19,-7 19,-17C73,42 66,32 54,24z"/>
    <path android:fillColor="#FFFFFF" android:pathData="M50,47h8v35h-8z"/>
    <path android:fillColor="#00D66B" android:pathData="M54,33c-7,7 -10,13 -10,19 0,6 4,10 10,10s10,-4 10,-10c0,-6 -3,-12 -10,-19z"/>
    <path android:fillColor="#FFFFFF" android:pathData="M25,91h58v5h-58z"/>
</vector>
''', encoding="utf-8")

manifest = root / "AndroidManifest.xml"
manifest_text = manifest.read_text(encoding="utf-8")
manifest_text, n = re.subn(
    r'android:label="[^"]+"',
    'android:label="مزرعة جميلة وذكية" android:icon="@drawable/ic_smartfarm_launcher" android:roundIcon="@drawable/ic_smartfarm_launcher"',
    manifest_text, count=1
)
if n != 1:
    raise SystemExit("Could not update application label and launcher icon in AndroidManifest.xml")
manifest.write_text(manifest_text, encoding="utf-8")

main.write_text(source, encoding="utf-8")
print("Modern home grid applied; horizontal bottom navigation removed; all original destinations retained; launcher icon and app label updated.")
