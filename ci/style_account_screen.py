#!/usr/bin/env python3
from pathlib import Path

p = Path("SmartFarmAI/app/src/main/java/com/smartfarm/ai/AccountAuth.kt")
s = p.read_text(encoding="utf-8")

old = """Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surface)) {
            Column(Modifier.fillMaxWidth().padding(20.dp),horizontalAlignment=androidx.compose.ui.Alignment.CenterHorizontally,
                verticalArrangement=Arrangement.spacedBy(8.dp)) {
                Text("🌱",style=MaterialTheme.typography.displaySmall)
                Text("SmartFarmAI",style=MaterialTheme.typography.headlineMedium,color=MaterialTheme.colorScheme.primary)
                Text("مزرعتك الذكية في مكان واحد",style=MaterialTheme.typography.bodyMedium)
            }
        }"""
new = """Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=androidx.compose.ui.graphics.Color(0xFF075B35)),
            elevation=CardDefaults.cardElevation(defaultElevation=8.dp)) {
            Column(Modifier.fillMaxWidth().padding(22.dp),horizontalAlignment=androidx.compose.ui.Alignment.CenterHorizontally,
                verticalArrangement=Arrangement.spacedBy(9.dp)) {
                Text("🌿",style=MaterialTheme.typography.displaySmall)
                Text("مزرعة جميلة وذكية",style=MaterialTheme.typography.headlineMedium,color=androidx.compose.ui.graphics.Color.White)
                Text("حسابك ومزامنة بيانات المزرعة",style=MaterialTheme.typography.bodyMedium,color=androidx.compose.ui.graphics.Color(0xFFB8F3D2))
            }
        }"""
if old not in s:
    raise SystemExit("Account header block did not match; refusing a partial style patch.")
s = s.replace(old, new, 1)
s = s.replace(
    "Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surfaceVariant)) {",
    "Card(Modifier.fillMaxWidth(),colors=CardDefaults.cardColors(containerColor=androidx.compose.ui.graphics.Color(0xFF0A4931)), elevation=CardDefaults.cardElevation(defaultElevation=5.dp)) {",
    1
)
s = s.replace(
    'Text("لا تُرفع كلمات مرور الكاميرات أو أسرار الأجهزة إلى الحساب.",\n            style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)',
    'Text("حماية الحساب: لا تُرفع كلمات مرور الكاميرات أو أسرار الأجهزة إلى الحساب.",\n            style=MaterialTheme.typography.bodySmall,color=androidx.compose.ui.graphics.Color(0xFFB8D8C5))',
    1
)
p.write_text(s, encoding="utf-8")
print("Account screen styled in the approved dark-green visual system; auth behavior unchanged.")
