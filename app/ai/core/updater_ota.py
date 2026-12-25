import os
import sys
import json
import urllib.request
import subprocess
from pathlib import Path

from app.ai.core.update_repository import (
    RepositoryConfigurationError,
    api_headers,
    discard_repository_cache,
    download_headers,
    repository_api_url,
    resolve_repository,
    validate_release_download_url,
)


def get_current_version() -> str:
    try:
        if hasattr(sys, '_MEIPASS'):
            base_dir = Path(sys._MEIPASS)
        else:
            base_dir = Path(__file__).resolve().parent.parent

        version_file = base_dir / "app_version.txt"
        if version_file.exists():
            return version_file.read_text(encoding='utf-8').strip()
    except Exception:
        pass
    return "1.0.0"


def parse_semver(ver: str) -> tuple:
    if ver.startswith('v'):
        ver = ver[1:]
    parts = ver.split('.')
    return tuple(int(x) if x.isdigit() else 0 for x in parts)


def _active_repository():
    try:
        return resolve_repository()
    except RepositoryConfigurationError as exc:
        print(f"[OTA] {exc}")
        return None


def check_for_updates() -> dict | None:
    """Checks the GitHub API for a new release. Returns release data if an update is available."""
    discard_repository_cache()
    repository = _active_repository()
    if repository is None:
        return None

    url = repository_api_url(repository, "releases/latest")
    try:
        req = urllib.request.Request(url, headers=api_headers("OmegaNexusPrime-OTA"))
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode('utf-8'))

            latest_version = data.get('tag_name', '')
            if not latest_version:
                return None

            current = parse_semver(get_current_version())
            latest = parse_semver(latest_version)

            if latest > current:
                assets = data.get('assets', [])
                setup_asset = next(
                    (
                        a
                        for a in assets
                        if 'setup' in a.get('name', '').lower()
                        or 'installer' in a.get('name', '').lower()
                    ),
                    None,
                )
                if not setup_asset:
                    setup_asset = next(
                        (a for a in assets if a.get('name', '').endswith('.exe')),
                        None,
                    )

                if setup_asset:
                    download_url = setup_asset.get('browser_download_url')
                    if not download_url:
                        return None
                    validate_release_download_url(download_url, repository)
                    return {
                        'version': latest_version,
                        'url': download_url,
                        'size': setup_asset.get('size', 0),
                        'notes': data.get('body', ''),
                        # GitHub exposes "sha256:<hex>" when release asset digests
                        # are available; absent means we cannot verify the file.
                        'digest': str(setup_asset.get('digest') or '').strip()
                    }
    except Exception as e:
        print(f"[OTA] Failed to check for updates: {e}")
    return None


def _sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _allow_unverified_updates() -> bool:
    return os.environ.get("OMEGA_NEXUS_PRIME_ALLOW_UNVERIFIED_UPDATE", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def download_and_apply_update(url: str, ui_callback=None, expected_digest: str | None = None):
    """Download the setup executable, verify it, then trigger installation.

    A downloaded installer is only executed when its SHA-256 matches the digest
    published with the release. If the release carries no digest, the update is
    not launched automatically unless the operator explicitly opts in.
    """
    repository = _active_repository()
    if repository is None:
        return False
    try:
        validate_release_download_url(url, repository)
        from app.ai.core.user_paths import get_user_data_dir

        update_dir = get_user_data_dir() / "updates"
        update_dir.mkdir(parents=True, exist_ok=True)
        setup_path = update_dir / "OmegaNexusPrime_Setup_Update.exe"

        req = urllib.request.Request(url, headers=download_headers(url))
        with urllib.request.urlopen(req, timeout=15) as response:
            total_size = int(response.info().get('Content-Length', 0))
            downloaded = 0

            with open(setup_path, 'wb') as f:
                while True:
                    chunk = response.read(8192)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if ui_callback and total_size > 0:
                        progress = int((downloaded / total_size) * 100)
                        ui_callback(progress)

        if not setup_path.exists():
            print("[OTA] Download did not produce an installer file.")
            return False

        digest = str(expected_digest or "").strip()
        if digest.startswith("sha256:"):
            expected = digest.split(":", 1)[1].strip().lower()
            actual = _sha256_file(setup_path).lower()
            if not expected or actual != expected:
                print("[OTA] Digest mismatch — refusing to run the downloaded installer.")
                try:
                    setup_path.unlink(missing_ok=True)
                except OSError:
                    pass
                return False
            print("[OTA] Installer digest verified.")
        elif not _allow_unverified_updates():
            print("[OTA] The release publishes no SHA-256 digest, so the installer cannot be verified.")
            print("[OTA] Refusing to run it automatically.")
            print(f"[OTA] Download kept for manual review: {setup_path}")
            print("[OTA] Set OMEGA_NEXUS_PRIME_ALLOW_UNVERIFIED_UPDATE=1 to override.")
            return False
        else:
            print("[OTA] Running an unverified installer because the override is enabled.")

        print(f"[OTA] Launching silent updater: {setup_path}")
        DETACHED_PROCESS = 0x00000008
        subprocess.Popen(
            [str(setup_path), "--silent"],
            creationflags=subprocess.CREATE_NO_WINDOW | DETACHED_PROCESS,
        )
        sys.exit(0)

    except Exception as e:
        print(f"[OTA] Failed to download or apply update: {e}")
    return False
