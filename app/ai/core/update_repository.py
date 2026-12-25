"""Resolve the GitHub repository used for update and release checks."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

REPOSITORY_ENV = "OMEGA_NEXUS_PRIME_REPOSITORY"
SETTINGS_KEY = "update_repository"
GITHUB_API_ROOT = "https://api.github.com"
_GITHUB_HOSTS = {"github.com", "www.github.com"}
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,38})$")
_REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_SCP_REMOTE_RE = re.compile(
    r"^(?:(?P<user>[^@/\s]+)@)?github\.com:(?P<path>[^\s]+)$",
    re.IGNORECASE,
)


class RepositoryConfigurationError(RuntimeError):
    """Raised when no usable GitHub repository is configured."""


class ReleaseDownloadError(ValueError):
    """Raised when a release asset URL is not a trusted GitHub download."""


@dataclass(frozen=True)
class GitHubRepository:
    full_name: str
    remote_url: str
    source: str


def default_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _configured_repository() -> str:
    value = os.environ.get(REPOSITORY_ENV, "").strip()
    if value:
        return value
    try:
        from memory.config_manager import get_setting

        value = get_setting(SETTINGS_KEY, "")
    except Exception:
        return ""
    return str(value or "").strip()


def _origin_url(base_dir: Path) -> str | None:
    marker = base_dir / ".git"
    if not marker.exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(base_dir), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _validated_full_name(owner: str, repository: str) -> str:
    owner = owner.strip()
    repository = repository.strip()
    if repository.endswith(".git"):
        repository = repository[:-4]
    if not owner or not repository:
        raise RepositoryConfigurationError(
            "GitHub repository must include both an owner and a repository name."
        )
    if not _OWNER_RE.fullmatch(owner) or not _REPOSITORY_RE.fullmatch(repository):
        raise RepositoryConfigurationError(
            f"Invalid GitHub repository coordinates: {owner}/{repository}."
        )
    if owner in {".", ".."} or repository in {".", ".."}:
        raise RepositoryConfigurationError("Invalid GitHub repository coordinates.")
    return f"{owner}/{repository}"


def parse_github_repository(
    value: str,
    *,
    source: str = "configuration",
) -> GitHubRepository:
    """Parse OWNER/REPOSITORY or a github.com remote URL."""
    text = str(value or "").strip()
    if not text:
        raise RepositoryConfigurationError(
            f"No GitHub repository is configured. Set {REPOSITORY_ENV}=OWNER/REPOSITORY, "
            f"set '{SETTINGS_KEY}' in app_settings.json, or configure a GitHub origin."
        )

    ssh_remote = text.startswith("git@") or text.startswith("ssh://")
    scp_match = _SCP_REMOTE_RE.fullmatch(text)
    if scp_match:
        ssh_remote = True
        path = scp_match.group("path")
    else:
        parsed = urlparse(text)
        if parsed.scheme:
            host = (parsed.hostname or "").lower()
            if host not in _GITHUB_HOSTS:
                raise RepositoryConfigurationError(
                    f"Update repository must be hosted on github.com, not {host or 'an unknown host'}."
                )
            path = parsed.path
        else:
            normalized = text.strip().lstrip("/")
            head, sep, tail = normalized.partition("/")
            if sep and head.lower() in _GITHUB_HOSTS:
                path = tail
            else:
                path = text

    path = path.strip().strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = [part for part in path.split("/") if part]
    if len(parts) != 2:
        raise RepositoryConfigurationError(
            f"Invalid GitHub repository '{value}'. Expected OWNER/REPOSITORY."
        )

    full_name = _validated_full_name(parts[0], parts[1])
    if ssh_remote:
        remote_url = f"git@github.com:{full_name}.git"
    else:
        remote_url = f"https://github.com/{full_name}.git"
    return GitHubRepository(full_name=full_name, remote_url=remote_url, source=source)


def resolve_repository(
    base_dir: Path | str | None = None,
    *,
    explicit: str | None = None,
) -> GitHubRepository:
    """Resolve explicit owner configuration first, then the checkout origin."""
    configured = _configured_repository() if explicit is None else str(explicit).strip()
    if configured:
        return parse_github_repository(configured, source="configuration")

    root = Path(base_dir) if base_dir is not None else default_base_dir()
    origin = _origin_url(root)
    if origin:
        return parse_github_repository(origin, source="git-origin")

    raise RepositoryConfigurationError(
        "No GitHub update repository is configured. "
        f"Set {REPOSITORY_ENV}=OWNER/REPOSITORY, set '{SETTINGS_KEY}' in "
        "app_settings.json, or add a GitHub 'origin' remote to the checkout."
    )


def api_headers(user_agent: str = "OmegaNexusPrime-Updater") -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": user_agent,
    }
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def repository_api_url(repository: GitHubRepository | str, suffix: str) -> str:
    full_name = repository.full_name if isinstance(repository, GitHubRepository) else str(repository)
    return f"{GITHUB_API_ROOT}/repos/{full_name}/{suffix.lstrip('/')}"


def validate_release_download_url(
    url: str,
    repository: GitHubRepository | str | None = None,
) -> str:
    parsed = urlparse(str(url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        raise ReleaseDownloadError("Release download URL must use HTTPS.")
    if host in _GITHUB_HOSTS:
        if repository is not None:
            full_name = (
                repository.full_name
                if isinstance(repository, GitHubRepository)
                else str(repository)
            )
            prefix = f"/{full_name}/releases/download/"
            if not parsed.path.startswith(prefix):
                raise ReleaseDownloadError(
                    "Release download URL does not belong to the configured repository."
                )
        return str(url)
    if host == "objects.githubusercontent.com":
        return str(url)
    raise ReleaseDownloadError(f"Untrusted release download host: {host}.")


def download_headers(url: str) -> dict[str, str]:
    parsed = urlparse(str(url or ""))
    headers = {"User-Agent": "OmegaNexusPrime-OTA"}
    if (parsed.hostname or "").lower() in _GITHUB_HOSTS:
        token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    return headers


def discard_repository_cache() -> None:
    """Remove the local repository resolution cache file."""
    try:
        from app.ai.core.user_paths import get_user_data_dir

        cache = get_user_data_dir() / "updates" / "repository.json"
        cache.unlink(missing_ok=True)
    except (ImportError, OSError):
        pass
