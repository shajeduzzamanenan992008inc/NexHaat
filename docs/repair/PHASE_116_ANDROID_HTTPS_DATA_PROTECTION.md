# PHASE 116 — Android HTTPS-Only & Data Protection Verification

**Date:** 2026-12-24  
**Status:** `HARDENED_SOURCE_VERIFIED` (runtime/Gradle build `BLOCKED`)

## 1. Network Security Configuration

| File | `cleartextTrafficPermitted="true"` | Trust Anchor | XML Parse |
|---|---|---|---|
| `android/app/src/main/res/xml/network_security_config.xml` (`354B`, SHA-256 `1abb973ee67d9ae2...5e5c7878`) | `False` (`base-config cleartextTrafficPermitted="false"`) | `system` | `PASS` |
| `android/app/src/debug/res/xml/network_security_config.xml` | `True` (debug builds only) | `system` | `PASS` |

## 2. Kotlin Static Security Scan (`109` `.kt` files)

- `WebView` references: **0**
- `http://` literals in `android/app/src/main/`: **0**
- `http://` literals in `android/app/src/test/`: **2 files** (unit tests only):
  - `android/app/src/test/java/com/nexhaat/app/data/remote/ImageUrlResolverTest.kt` (lines 23, 69, 70: `http://10.0.2.2:5000/...`)
  - `android/app/src/test/java/com/nexhaat/app/data/remote/MediaBaseUrlResolverTest.kt` (lines 8, 36: `http://10.0.2.2:5000/...`)

## 3. Backup & Data-Extraction Rules

- `android/app/src/main/res/xml/backup_rules.xml`: `PASS` XML — excludes `device.xml` and `nexhaat_biometric_prefs.xml` from `sharedpref`.
- `android/app/src/main/res/xml/data_extraction_rules.xml`: `PASS` XML — excludes `device.xml` and `nexhaat_biometric_prefs.xml` from both `<cloud-backup>` and `<device-transfer>`.
- `android/app/src/main/AndroidManifest.xml`: `PASS` XML.
- Total XML checks: **5/5 OK**.
- **Residual note:** Both backup XMLs keep `<include domain="sharedpref" path="."/>` (non-excluded preferences would still be backed up); verify no sensitive session/PII tokens are stored outside excluded files during Android runtime testing.
