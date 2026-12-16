# SmartFarmAI 0.6.2

Android-only farm assistant for the user's orchard and farm.

## Current build
- App version: 0.6.2 (versionCode 15)
- Latest confirmed published build: [Build 80](https://github.com/cherifmerah22-coder/SmartFarmAI/releases/tag/smartfarmai-v0.6.2-build-80)
- Latest source includes stricter camera enrollment validation; the next Android build is tracked in [GitHub Actions](https://github.com/cherifmerah22-coder/SmartFarmAI/actions).
- Offline model: Qwen2.5 3B Instruct GGUF, bundled in the APK.
- Farm weather coordinates are fixed to 35.798002, 5.912294.
- The assistant is advisory only: it never operates irrigation valves, pumps, pesticide equipment, or other physical systems.
- Current source adds a farm journal for manually entered orchard, irrigation, poultry, dog, electricity and finance records.
- Current source adds an optional secure cloud-AI client; the user must deploy `backend/cloudflare-worker` and configure server-side secrets before it can connect.

## Build and verification
GitHub Actions extracts the committed source archive, applies the source-generation scripts, runs Android unit tests, builds the APK, verifies its package/model/checksum, splits it into release parts, and publishes a release.

Unit-test failure is a blocking workflow failure; the APK will not be published if tests fail.

## Cloud AI backend
- Deploy instructions and endpoints are documented in `backend/cloudflare-worker/README.md`.
- `OPENAI_API_KEY` and `APP_ACCESS_TOKEN` are Worker secrets. The Android app stores only the Worker URL and access token using encrypted preferences; the OpenAI API key never enters the APK.
- The cloud feature is not live until the Worker is deployed and secrets are configured. Backend helper tests run in CI.

## Camera enrollment safety\n- Camera credentials are stored using Android EncryptedSharedPreferences.\n- Saving requires a successful TCP reachability test for the exact host, port, protocol, RTSP path, username, and password values used at test time. Changing connection details invalidates the prior test.\n- A successful TCP test is not authentication or proof of a video stream. Newly saved cameras remain inactive until RTSP playback reaches the player-ready state. RTSP must be tested on each real camera; ONVIF/P2P vendor apps are not automatically supported.\n- CI runs a dedicated regression check for these safeguards before Gradle build.\n\n## Important limitations
- The local model requires substantial storage and RAM; test on the target Android phone.
- Speech recognition and Arabic text-to-speech use Android speech services installed on the phone. Algerian Arabic quality depends on those services and is not guaranteed by the app alone.
- Cloud AI through OpenAI requires a separately deployed secure backend and a server-side API key. Never put an OpenAI API key in the APK or source repository.
- Camera network reachability is not proof of RTSP/ONVIF compatibility. Actual camera stream, credentials, playback, and PTZ support must be verified against each physical camera. No NVR/PC is assumed.
- A successful CI build is not a substitute for field testing on the user's phone, cameras, and farm equipment.

## Build source
- `SmartFarmAI-source-v0.5.6.zip`
- `ci/apply_hybrid_ai.py`
- `ci/finalize_farm.py`


## Email account and offline-first farm sync (implementation foundation)
The account/sync architecture and Supabase SQL migrations are now committed:
- `docs/account-cloud-sync-design.md`
- `backend/supabase/migrations/0001_account_sync.sql`
- `backend/supabase/migrations/0002_devices_and_private_media.sql`

The selected product behavior is email/password authentication with offline-first local operation. Room remains the local data store; cloud sync is a separate, queued process. The local AI model remains on-device. Camera credentials and device secrets are excluded from cloud farm records.

**Not yet active in the APK:** the Android authentication screens, encrypted session storage, Room outbox/migrations, sync worker, account linking UI, and two-device integration tests still need implementation against the extracted Android source. A Supabase project URL and publishable key are also required. Do not treat the SQL foundation or a successful APK build as proof that sign-in or sync is live.

Before production use:
1. Create a Supabase project and enable email/password authentication plus email verification.
2. Apply migrations in filename order from `backend/supabase/migrations/`.
3. Configure only the Supabase project URL and publishable/anon key in the Android build; never put a service-role key in the APK.
4. Implement and test account linking with a backup/export path before any existing local farm data is uploaded.
5. Test offline edits, reconnect/retry, duplicate mutation delivery, conflicts, viewer restrictions, and remote device revocation on two physical devices.

## Android email account (optional)

The Android build now includes an optional email sign-in, account creation, and password-recovery screen. It uses Supabase Auth REST endpoints and stores the returned session encrypted with an Android Keystore AES-GCM key. The app does not require an account at startup and local farm data remains available offline.

The build accepts the public Supabase project URL and publishable/anon key through the `SUPABASE_URL` and `SUPABASE_ANON_KEY` GitHub Actions secrets. If these are not configured, the account screen clearly reports that cloud accounts are not configured; local app use remains available. Never add a Supabase service-role key to the Android build.

This is the authentication UI/session foundation only. Farm workspace creation, Room outbox, background sync, conflict resolution, device management UI, and two-device integration testing remain future implementation steps. The SQL migrations are not applied to a live Supabase project until the project is configured.
