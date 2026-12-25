import os
import sys
import subprocess
import threading
import time
from pathlib import Path

import requests
from PyQt6.QtCore import QObject, pyqtSignal

from app.ai.core.update_repository import (
    GitHubRepository,
    RepositoryConfigurationError,
    api_headers,
    default_base_dir,
    discard_repository_cache,
    repository_api_url,
    resolve_repository,
)


def _repo_from_remote_url(remote_url: str) -> str | None:
    from app.ai.core.update_repository import parse_github_repository

    try:
        return parse_github_repository(remote_url).full_name
    except RepositoryConfigurationError:
        return None


class UpdateChecker(QObject):
    update_available_sig = pyqtSignal(str)

    def __init__(self, branch="main", base_dir: Path | str | None = None):
        super().__init__()
        self.branch = branch
        self.base_dir = Path(base_dir) if base_dir is not None else default_base_dir()
        self._repository: GitHubRepository | None = None
        self._repo_full_name: str | None = None
        self._stop_event = threading.Event()
        self._check_thread = None
        self.last_error: str | None = None

    def start(self):
        discard_repository_cache()
        if self._check_thread is None:
            self._check_thread = threading.Thread(
                target=self._check_loop,
                daemon=True,
                name="updater-thread",
            )
            self._check_thread.start()

    def stop(self):
        self._stop_event.set()
        if self._check_thread:
            self._check_thread.join(timeout=1.0)

    def _get_local_hash(self):
        try:
            output = subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=self.base_dir,
                stderr=subprocess.DEVNULL,
            )
            return output.decode("utf-8").strip()
        except Exception:
            return None

    def _headers(self):
        return api_headers("OmegaNexusPrime-Updater")

    def _get_repo_full_name(self):
        if self._repo_full_name:
            return self._repo_full_name
        try:
            repository = resolve_repository(self.base_dir)
        except RepositoryConfigurationError as exc:
            self.last_error = str(exc)
            print(f"[Updater] {exc}")
            return None
        self._repository = repository
        self._repo_full_name = repository.full_name
        self.last_error = None
        return self._repo_full_name

    def _get_remote_hash(self):
        repo_full_name = self._get_repo_full_name()
        if not repo_full_name:
            return None
        url = repository_api_url(repo_full_name, f"commits/{self.branch}")
        try:
            response = requests.get(url, timeout=10, headers=self._headers())
            if response.status_code == 200:
                data = response.json()
                return data.get("sha")
        except Exception as e:
            print(f"[Updater] Error fetching remote hash: {e}")
        return None

    def _check_loop(self):
        while not self._stop_event.is_set():
            local_hash = self._get_local_hash()
            remote_hash = self._get_remote_hash()

            if local_hash and remote_hash and local_hash != remote_hash:
                print(f"[Updater] Update detected! Local: {local_hash[:7]}, Remote: {remote_hash[:7]}")
                self.update_available_sig.emit(remote_hash)
                break

            for _ in range(3600):
                if self._stop_event.is_set():
                    break
                time.sleep(1)


def _git(root: Path, *args: str):
    return subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def apply_update_and_restart(branch: str = "main", base_dir: Path | str | None = None):
    print("[Updater] Applying update...")
    try:
        root = Path(base_dir) if base_dir is not None else default_base_dir()

        # Never discard uncommitted work. A dirty tree means the user (or an
        # autonomous engine) has local changes we must not overwrite.
        status = _git(root, "status", "--porcelain")
        if status.returncode != 0 or status.stdout.strip():
            print("[Updater] Local changes detected; refusing to update automatically.")
            print("[Updater] Commit or stash your changes, then retry the update.")
            return

        repository = resolve_repository(root)
        remote = "origin" if repository.source == "git-origin" else repository.remote_url
        fetch = _git(root, "fetch", remote, branch)
        if fetch.returncode != 0:
            print(f"[Updater] Failed to fetch updates: {fetch.stderr.strip()[:200]}")
            return

        # Fast-forward only: this cannot rewrite history or drop local commits.
        merge = _git(root, "merge", "--ff-only", "FETCH_HEAD")
        if merge.returncode != 0:
            print("[Updater] Update is not a fast-forward; manual resolution required.")
            return

        print("[Updater] Update applied successfully. Restarting application...")
        os.execv(sys.executable, [sys.executable, *sys.argv])
    except Exception as e:
        print(f"[Updater] Failed to apply update: {e}")
