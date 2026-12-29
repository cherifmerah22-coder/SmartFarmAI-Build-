from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
m1 = root / "backend/supabase/migrations/0001_account_sync.sql"
m2 = root / "backend/supabase/migrations/0002_devices_and_private_media.sql"
design = root / "docs/account-cloud-sync-design.md"

for path in (m1, m2, design):
    if not path.is_file() or path.stat().st_size < 100:
        raise SystemExit(f"Missing or unexpectedly small account-sync file: {path}")

base = m1.read_text()
devices = m2.read_text()
for table in ("farms", "farm_members", "farm_sync_records"):
    if not re.search(rf"create table if not exists public\.{table}\b", base, re.I):
        raise SystemExit(f"Missing table: {table}")
    if not re.search(rf"alter table public\.{table} enable row level security", base, re.I):
        raise SystemExit(f"RLS is not enabled for {table}")

for required in (
    "create_farm_workspace",
    "auth.uid()",
    "unique (farm_id, mutation_id)",
    "array['owner','editor']",
    "array['owner']",
):
    if required.lower() not in base.lower():
        raise SystemExit(f"Missing account security requirement: {required}")

if "service_role" in base.lower() or "service_role" in devices.lower():
    raise SystemExit("Service-role credential must never be stored in migrations or shipped to clients")

for required in (
    "farm_devices",
    "revoked_at",
    "smartfarmai-farm-private",
    "farm members can read private farm media",
    "farm editors can upload private farm media",
    "farm owners can delete private farm media",
):
    if required.lower() not in devices.lower():
        raise SystemExit(f"Missing device/media security requirement: {required}")

print("SmartFarmAI account-sync migration checks passed.")

mutation_sql = root / "backend/supabase/migrations/0003_atomic_sync_mutations.sql"
if not mutation_sql.is_file():
    raise SystemExit("Missing atomic sync mutation migration")
mutation_source = mutation_sql.read_text()
for required in (
    "apply_farm_mutation",
    "expected_revision",
    "SYNC_CONFLICT",
    "already_applied",
    "auth.uid()",
    "security definer",
    "revoke all on function",
):
    if required.lower() not in mutation_source.lower():
        raise SystemExit(f"Missing atomic sync safeguard: {required}")
if 'drop policy if exists "owners and editors can insert farm records"' not in mutation_source.lower():
    raise SystemExit("Direct writes must be disabled after the checked RPC is installed")
print("Atomic revision-checked sync RPC checks passed.")

# Optional Android email auth must be present without forcing login or shipping a secret key.
android_auth = root / "SmartFarmAI/app/src/main/java/com/smartfarm/ai/AccountAuth.kt"
android_patch = root / "ci/apply_account_auth.py"
workflow = root / ".github/workflows/android-apk.yml"
for path in (android_auth, android_patch, workflow):
    if not path.is_file():
        raise SystemExit(f"Missing Android account integration file: {path}")
auth_source = android_auth.read_text()
patch_source = android_patch.read_text()
workflow_source = workflow.read_text()
for required in (
    "AndroidKeyStore",
    "AES/GCM/NoPadding",
    "/auth/v1/token?grant_type=password",
    "/auth/v1/signup",
    "/auth/v1/recover",
    "fun logout",
    "fun refresh(session:SmartFarmSession)",
    "grant_type=refresh_token",
    "refreshFailed",
    "fun AccountScreen",
):
    if required.lower() not in auth_source.lower():
        raise SystemExit(f"Missing Android account capability: {required}")
for required in ("buildConfig = true", "android.permission.INTERNET", "18 -> AccountScreen"):
    if required not in patch_source:
        raise SystemExit(f"Missing Android auth build integration: {required}")
if "python3 ci/apply_account_auth.py" not in workflow_source:
    raise SystemExit("Android workflow does not apply the account integration")
if "service_role" in auth_source.lower() or "service_role" in patch_source.lower():
    raise SystemExit("A service-role credential must never be shipped in the Android app")
print("Android optional email auth and encrypted-session integration checks passed.")

# Storage object paths are validated in a guarded function, not by relying on WHERE order.
storage_sql = m2.read_text()
if "safe_farm_uuid_from_path" not in storage_sql:
    raise SystemExit("Private media policies must use safe UUID path parsing")
if "((storage.foldername(name))[1])::uuid" in storage_sql:
    raise SystemExit("Unsafe direct UUID cast remains in private media policies")
if "with check (\n  bucket_id = 'smartfarmai-farm-private'\n  and public.safe_farm_uuid_from_path(name) is not null" not in storage_sql:
    raise SystemExit("Private media UPDATE policy must validate bucket and farm folder on write")
print("Private media storage path cast-safety checks passed.")


# Room's local outbox must capture writes, updates and deletes for every farm table.
room_patch = root / "ci/apply_room_sync.py"
if not room_patch.is_file():
    raise SystemExit("Missing Room offline outbox patch")
patch_source = room_patch.read_text()
for required in ("MIGRATION_8_9", "farm_sync_outbox", "mutationId", "CREATE UNIQUE INDEX", "farm_sync_outbox(entityType,recordId,operation,mutationId,createdAt)", "randomblob(4)", "trees", "sqlite_master", "tableExists", "if (tableExists)", "_insert AFTER INSERT", "_update AFTER UPDATE", "_delete AFTER DELETE", "pendingSyncChanges", "acknowledgeSyncChanges"):
    if required not in patch_source:
        raise SystemExit(f"Missing offline change journal safeguard: {required}")
if "DROP TABLE" in patch_source.upper() or "clearAllTables" in patch_source:
    raise SystemExit("Offline sync patch must never clear farm records")
print("Room offline change journal patch safeguards passed.")


# Authenticated paginated pull must include tombstones and stable cursor ordering.
pull_sql = root / "backend/supabase/migrations/0004_pull_farm_changes.sql"
if not pull_sql.is_file():
    raise SystemExit("Missing authenticated farm change pull migration")
pull_source = pull_sql.read_text().lower()
for required in (
    "get_farm_changes",
    "auth.uid()",
    "is_farm_member(target_farm)",
    "security definer",
    "revoke all on function",
    "grant execute on function",
    "order by r.updated_at asc, r.record_id asc",
    "r.deleted_at",
    "greatest(1, least(coalesce(requested_limit, 200), 500))",
):
    if required not in pull_source:
        raise SystemExit(f"Missing pull API safeguard: {required}")
if "service_role" in pull_source:
    raise SystemExit("Pull API must not require a service-role key")
print("Authenticated paginated farm change pull RPC checks passed.")

# The one-file Supabase setup bundle and Arabic deployment guide must stay aligned
# with the individual migrations; this prevents users from applying stale SQL.
bundle = root / "backend/supabase/SMARTFARMAI_SETUP.sql"
guide = root / "docs/SUPABASE_SETUP_AR.md"
if not bundle.is_file() or not guide.is_file():
    raise SystemExit("Missing Supabase one-file setup bundle or Arabic setup guide")
bundle_source = bundle.read_text()
for migration in (m1, m2, mutation_sql, pull_sql):
    if migration.read_text() not in bundle_source:
        raise SystemExit(f"Supabase setup bundle is missing current migration: {migration.name}")
guide_source = guide.read_text()
for required in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "service_role", "المزامنة الفعلية", "لا تُرفع كلمات مرور الكاميرات"):
    if required.lower() not in guide_source.lower():
        raise SystemExit(f"Arabic Supabase setup guide missing security/setup note: {required}")
print("Supabase one-file setup bundle and Arabic deployment guide checks passed.")


# Android sync client must be applied to the recovered source before compilation.
sync_engine = root / "SmartFarmAI/app/src/main/java/com/smartfarm/ai/FarmSyncEngine.kt"
sync_template = root / "ci/templates/FarmSyncEngine.kt"
sync_patch = root / "ci/apply_farm_sync_client.py"
for path in (sync_engine, sync_template, sync_patch):
    if not path.is_file() or path.stat().st_size < 500:
        raise SystemExit(f"Missing Android farm sync implementation file: {path}")
engine_source = sync_engine.read_text()
patch_source = sync_patch.read_text()
for required in (
    "create_farm_workspace",
    "farm_members?select=farm_id",
    "farm_devices?on_conflict=",
    "apply_farm_mutation",
    "get_farm_changes",
    "farm_sync_outbox",
    "farm_sync_state",
    "remoteRevision",
    "bootstrap_complete",
    "bindLocalDatabase",
    "bindLocalAccount",
    "owner_email",
    "FarmCatalog seeds the same deterministic tree IDs",
    "غير مفحوصة",
    "owner_user_id",
    "SYNC_CONFLICT",
    "photoUri",
    "trees:",
    "requested_limit",
):
    if required.lower() not in engine_source.lower():
        raise SystemExit(f"Missing Android sync safeguard/capability: {required}")
if engine_source.rfind("val pulled = pullChanges") > engine_source.rfind("val pushed = pushPending"):
    raise SystemExit("Android sync must pull remote revisions before pushing queued local edits")
if "FarmSyncEngine.sync(" not in patch_source or "مزامنة بيانات المزرعة الآن" not in patch_source:
    raise SystemExit("Account screen does not expose the sync action")
if "service_role" in engine_source.lower():
    raise SystemExit("Service-role key must never be shipped in the Android sync client")
if "FarmSyncEngine.kt" not in patch_source:
    raise SystemExit("Sync installer does not install the Android sync engine")
print("Android offline-first sync client, per-device record IDs, revision conflicts, and account action checks passed.")


# Periodic sync must wait for network, reuse encrypted sessions, and stop after logout.
worker = root / "SmartFarmAI/app/src/main/java/com/smartfarm/ai/FarmPeriodicSyncWorker.kt"
account = root / "SmartFarmAI/app/src/main/java/com/smartfarm/ai/AccountAuth.kt"
if not worker.is_file():
    raise SystemExit("Missing periodic farm sync worker")
worker_source = worker.read_text()
account_source = account.read_text()
gradle_source = (root / "SmartFarmAI/app/build.gradle.kts").read_text()
if "androidx.work:work-runtime-ktx:" not in gradle_source:
    raise SystemExit("WorkManager runtime dependency is missing")
for required in (
    "CoroutineWorker",
    "NetworkType.CONNECTED",
    "PeriodicWorkRequestBuilder<FarmPeriodicSyncWorker>(15, TimeUnit.MINUTES)",
    "SecureSessionStore.load(applicationContext)",
    "FarmSyncEngine.sync(",
    "Result.retry()",
    "enqueueUniquePeriodicWork",
    "ExistingPeriodicWorkPolicy.KEEP",
):
    if required not in worker_source:
        raise SystemExit(f"Periodic sync worker missing safeguard: {required}")
if "FarmSyncScheduler.schedule(context)" not in account_source:
    raise SystemExit("Authenticated account does not schedule periodic farm sync")
if "FarmSyncScheduler.cancel(context)" not in account_source:
    raise SystemExit("Account logout does not cancel periodic farm sync")
print("Network-constrained periodic farm sync and logout cancellation checks passed.")
