# NexHaat Phase 27 — Android Certification Report

## Static Configuration Inspection (Verified)
- **Project:** `android/` (`namespace = "com.nexhaat.app"`, `compileSdk = 36`, `targetSdk = 36`, `minSdk = 24`, `versionCode = 1`, `versionName = "1.0.0"`, Kotlin/JVM 17, Jetpack Compose, Hilt, Retrofit + kotlinx.serialization, OkHttp, Coil, Paging 3, DataStore, Biometric, security-crypto).
- **Network Security (`android/app/src/main/res/xml/network_security_config.xml`):**
  - `base-config cleartextTrafficPermitted="false"` with system CA trust anchors (HTTPS enforced for production).
  - Cleartext allowed strictly for emulator/local loopback (`10.0.2.2`, `localhost`, `127.0.0.1`).
- **Backup Rules (`android/app/src/main/res/xml/backup_rules.xml`):**
  - `AndroidManifest.xml` has `android:allowBackup="true"` with exclusions for `device.xml` and `nexhaat_biometric_prefs.xml`. **Recommendation:** verify session cookie store / encrypted prefs are also excluded in `data_extraction_rules.xml` and `backup_rules.xml` before Play Store launch.
- **Release Build Configuration (`android/app/build.gradle.kts`):**
  - `isMinifyEnabled = false` on release build (consider enabling R8 minification/shrinking + tested ProGuard rules before store release).
  - `NEXHAAT_RELEASE_BASE_URL` defaults to placeholder `"https://RELEASE_BASE_URL_REPLACE_ME/"` and `releaseMediaBuildBlocked = true` when `NEXHAAT_MEDIA_BASE_URL` is unset or a placeholder.
  - Release signing credentials read strictly from environment / `android/local.properties` (never hardcoded).

## APK Validator Tests & Artifact Gap
- **`python3 tests/test_apk_validator.py`:** **PASS (`9 passed, 0 failed`)** — confirms cryptographic verification, manifest parsing, checksum validation, and rejection of unsigned/synthetic/zeroed-DEX APKs.
- **Open Artifact Issue (`BE-002`):** `APK/status.json` and `public/downloads/metadata.json` reference `APK/NexHaat.apk` / `/downloads/nexhaat.apk` (debug-signed `VERIFIED_TESTING`, `productionSigned: false`), neither of which is present in this workspace checkout.

## Blocked Android Checks
- `./gradlew :app:testDebugUnitTest`, `:app:assembleDebug`, `:app:bundleRelease`, Android Lint, signing, and physical device/emulator testing: **BLOCKED** (JDK 17 and Android SDK are not installed in this container).
