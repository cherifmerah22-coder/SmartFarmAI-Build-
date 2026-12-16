# SmartFarmAI account and multi-device sync design

## Approved product decisions
- Sign-in method: email + password (Supabase Auth).
- Offline-first: the Android app remains usable without a network connection.
- The farm is a cloud-owned workspace, not a device-owned profile.
- The existing farm records and fixed farm configuration must be preserved.
- First launch remains usable without forcing account creation. Account linking is offered from Settings; after linking, the owner can sign in on other devices.
- The local Qwen model remains on-device and works offline. Cloud sync and cloud AI are separate services.

## Architecture
1. Supabase Auth manages email/password credentials, email verification, password reset, and sessions. Passwords are never stored by SmartFarmAI.
2. Supabase Postgres stores farm workspaces, memberships, and versioned sync records. Row Level Security is mandatory.
3. Android Room remains the local source of truth while offline. Each local change is written to Room and an outbox in the same database transaction.
4. When connectivity returns, the sync worker uploads pending mutations with stable mutation IDs, then downloads remote changes using a server cursor.
5. The server uses an upsert keyed by (farm_id, mutation_id) to make retries idempotent. Records carry updated_at, deleted_at, device_id, and revision.
6. Conflicts are not silently overwritten. The first implementation uses server revision checks and surfaces conflicts for review; append-only journal entries are merged by mutation ID.
7. Media (tree photos, camera snapshots, reports) is uploaded separately to private object storage with per-farm access policies. Do not sync camera passwords or private keys as ordinary farm records.

## Roles
- owner: full access, membership/device management, export and account unlink.
- editor: create and edit farm records, no owner or security changes.
- viewer: read-only access.
The first owner is the authenticated user who claims the existing local farm during account linking. A farm can have only one owner.

## Existing farm configuration to preserve
Farm ID is generated once and persisted locally; never derive it from an email or device ID. Preserve the user's configured orchard, poultry, dogs, irrigation, reservoir, electricity, weather coordinates (35.798002, 5.912294), camera metadata, finance and journal data. The assistant remains advisory-only and must not operate pumps, valves, or spraying equipment.

## Security requirements
- Use Supabase Auth SDK; never implement password storage or custom password hashing in the Android app.
- Keep the Supabase anon/publishable key in app configuration only; never embed a service-role key.
- Enforce RLS for every table and private storage bucket.
- Verify email before enabling cross-device sign-in; support password reset.
- Store refresh tokens with Android encrypted storage and provide remote session revocation.
- Never upload camera usernames/passwords, local AI model files, or device secrets in farm sync.
- Use TLS; log no credentials, tokens, or sensitive farm payloads.

## Deployment prerequisites
A Supabase project is required. Configure its project URL and publishable/anon key as GitHub Actions secrets or build configuration values. Apply the SQL migration in `backend/supabase/migrations/0001_account_sync.sql`. The service-role key must remain server-side and must not be added to the APK.

## Implementation status
This repository currently contains the Android project as a source ZIP that the APK workflow extracts during CI; the checked-in repository does not contain the extracted Kotlin/Room source tree. Therefore Android Auth UI, Room outbox, migration, and sync worker changes must be made in the CI patch pipeline after inspecting the extracted source. Do not claim multi-device sync is active until an Android build and two-device integration test pass.

## Android authentication implementation status

Implemented in the Android build pipeline:
- Optional email sign-up, password sign-in, and recovery request through Supabase Auth REST.
- Encrypted session persistence using Android Keystore AES-GCM.
- Account screen reachable from the home dashboard; startup remains login-free.
- Build-time optional `SUPABASE_URL` and `SUPABASE_ANON_KEY`; an unconfigured build still works locally.
- Internet permission added only for network features; local Room records are not deleted or migrated for account login.

Not yet implemented or activated:
- Android sync worker that serializes Room rows, uploads outbox mutations through `apply_farm_mutation`, downloads pages through `get_farm_changes`, and acknowledges only confirmed uploads.
- Safe import/linking of existing Room farm data into the first cloud workspace.
- Conflict review/merge interface, role invitation UI, device management UI.
- Applying migrations 0001–0004 to a live Supabase project and two-device/offline-reconnect integration tests.

Implemented in the repository since the initial design:
- Room schema 9 outbox patch records insert/update/delete events locally without clearing farm tables.
- Migration `0003_atomic_sync_mutations.sql` provides authenticated idempotent revision-checked writes.
- Migration `0004_pull_farm_changes.sql` provides authenticated, paginated change reads with tombstones and a stable `(updated_at, record_id)` cursor.
- CI statically verifies the pull RPC membership check, page-size cap, cursor order, tombstones, and authenticated-only execution.

These pieces are a backend/local foundation only. They do not yet make multi-device synchronization active in the APK.

Never place a service-role key in the APK. Camera credentials and local AI model files are excluded from cloud account data.
