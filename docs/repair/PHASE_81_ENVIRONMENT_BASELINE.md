# PHASE 81 — Environment Capability & Source Baseline

**Project:** NexHaat (`shajeduzzamanenan992008inc/NexHaat`, branch `main`)  
**Date:** 2026-12-24  
**Status:** LOCALLY VERIFIED (remote provenance UNVERIFIABLE)

## Workspace & Git Status

| Check | Result | Classification |
|---|---|---|
| Working directory | `/app/applet` (63 top-level entries) | LOCALLY VERIFIED |
| `.git` directory | Absent (`False`) | BLOCKED |
| `git` binary | `git version 2.34.1` (`/usr/bin/git`) | LOCALLY VERIFIED |
| `gh` CLI | MISSING | BLOCKED |
| `GITHUB_TOKEN` / `GH_TOKEN` | Unset (redacted) | BLOCKED |
| Remote provenance (`main` HEAD) | Cannot verify without `.git` or auth | UNVERIFIABLE |

## Available & Unavailable Toolchains

- **Available:** Node `v22.24.0`, npm `10.9.9`, Bun `1.4.5`, Yarn symlink (`/usr/local/bin/yarn`), Python `3.11.2` (`venv` stdlib present), `git 2.34.1`, `curl`.
- **Unavailable:** Node 24, `nvm`/`fnm`/`volta`/`asdf`/`mise`/`n`, `pnpm`, `python` symlink, `pip`/`pip3`/`ensurepip`, `pytest`, `ruff`, `flask`, `alembic`, `psycopg`/`psycopg2`, `boto3`, `java`/`javac`/`gradle`, `ruby`/`bundle`, `psql`/`pg_dump`/`pg_isready`, `adb`/`sdkmanager`.
- **Secret env flags (all False):** `DATABASE_URL`, `GEMINI_API_KEY`, `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASS`, `BREVO_API_KEY`, `TELEGRAM_BOT_TOKEN`, `S3_BUCKET`, `AWS_ACCESS_KEY_ID`.

## Key Source File SHA-256 Baseline

| File | Bytes | SHA-256 |
|---|---|---|
| `package.json` | 2027 | `9d3002578fb5c845b9f19195fdc6e9d626691863fb7ecd67584020bce10acf33` |
| `package-lock.json` | 383607 | `41a4e57c10730390148287aa6d5d590c1356f8cf4474b2920ce1eb3b9d9a213d` |
| `bun.lock` | 187557 | `0c7594deeb5c2475f37e6a80063383e4adc078acb0e79298b4e84c5fbc0cd7d7` |
| `runtime.txt` | 12 | `343848b3d2a572650953f8357500fa36e2d2804af88c3cc210975f74da7f5b19` |
| `pyproject.toml` | 957 | `f4ecd21cc4c564def69715c4605a9bcdb3df34d18b661c62f6f0ebce813ef08e` |
| `requirements.txt` | 489 | `ef20d1217d1eac303bba8aa130b8aa5652818202dcb9cd76534c0d9296e8c73c` |
| `requirements-dev.txt` | 122 | `53e84ee09b822637326162d8b5fa65762881dc574f772dbbb447bb626d048ad7` |
| `.gitignore` | 2761 | `ed89048f1aa1084d75c2b9f3c4a80d943203b2530f3a022f4c4001c9f04b6e1f` |
| `.github/dependabot.yml` | 3373 | `dfe59fb4af8b73f9aa14847a127da77c9e8983cf821b3ec81c63a39c9e58d4d2` |
| `app/services/backup.py` | 7624 | `256bdea39f71ea42112dfac1679af210b1d9120e73577dd4e69d213622a4f38d` |
| `tests/test_backup_security.py` | 7757 | `7483b5f7509cf1431d41a1a2bd539f36f8547c8461d28e7a90999fe9a7263ce2` |
| `tests/test_apk_validator.py` | 12145 | `7da617db2acbff09d6d2517edd21ac8221183fff5c557d2c916cb3f0fb599acb` |
| `scripts/validate_repository_structure.py` (pre-Phase 86) | 13727 | `05d285d154fb037a2667a01c6d78557cd2c8668c3252d729a6bab37ff92f7b42` |
| `firestore.rules` | 2637 | `e58a1c9db01d72e95f0cd23b724baee16cb5b4aaf26e438f98d6226e8f20f427` |
| `firebase-blueprint.json` | 2316 | `4bc7da3a6d96aac3dcc6d0d3ea2a7e70ae4c744d65734ce2cc121ef0df847c80` |
| `server.ts` | 44601 | `9b368342bc37e06abe1b60f5806c79a599395a11f5db7f49416be78b65909d12` |
| `serverSecurity.ts` | 5185 | `5925313e3e2ee16c0740c00ae43abd9a94fd29fe6d1a4e5ddd3344f5cb075b5e` |
| `src/index.css` | 31006 | `7af48508bc05fa6d0db02507fc3b8fd01e1b759b4468ddd44166a25fe4104d33` |
| `src/components/Navbar.tsx` | 81931 | `e947907e3a43bae27a590dc38770ad36628e8eafd6f1c30db7db3f7ad2019a4e` |
| `src/components/Footer.tsx` | 7908 | `1e1d719b9d5e39a6bdf0265a6df1dd4090f3805d5157686d7b31d1158af6a0a3` |
| `src/components/PWAInstallButton.tsx` | 24162 | `ffa54df00d3be139aef52256a840c4350e374d19e1c8bdf69f5eed04426f9eaa` |
| `src/pages/HomePage.tsx` | 31876 | `ae5fdcd9557b65cb4067778a58e29f738fd9fab42479e2524affb5e1750c230b` |
| `LICENSE` | 12575 | `094bc641b323af27a31f86c48c20a9d745c9dfddc9fc0a0977518eb284033ea2` |
| `LICENSE-1` | — | MISSING (absent prior to Phase 81) |
| `AGENTS.md` | 23129 | `3a028f1e91c9a327da4166def82155cc7a1a5dd71ee9011415fa7d51318ab6b8` |

## Preserved Prior Modifications

Prior UI polish edits in `src/index.css`, `src/components/Navbar.tsx`, `src/components/Footer.tsx`, `src/components/PWAInstallButton.tsx`, and `src/pages/HomePage.tsx` were preserved untouched. `LICENSE` was preserved untouched.
