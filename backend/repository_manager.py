import os
import shutil
import stat
import subprocess
from typing import Optional, Tuple, List

from git import Repo

REPO_FOLDER = "repos"


def remove_readonly(func, path, excinfo):
    os.chmod(path, stat.S_IWRITE)
    func(path)


def delete_repo_folder(repo_id: int) -> None:
    """Remove the temporary cloned repository directory for a given repo_id."""
    path = os.path.join(REPO_FOLDER, str(repo_id))
    if os.path.exists(path):
        shutil.rmtree(path, onerror=remove_readonly)


def clone_repository(repo_url: str, repo_id: int) -> Tuple[str, str]:
    path = os.path.join(REPO_FOLDER, str(repo_id))

    if os.path.exists(path):
        shutil.rmtree(path, onerror=remove_readonly)

    Repo.clone_from(repo_url, path)
    repo = Repo(path)
    commit_hash = repo.head.commit.hexsha
    return commit_hash, path


def get_changed_files(
    repo_path: str,
    old_commit: str,
    new_commit: str,
) -> Optional[Tuple[List[str], List[str]]]:
    """Return (changed_or_added_files, deleted_files) between two commits, or None if unavailable."""
    if not old_commit or not new_commit:
        return None
    if old_commit == new_commit:
        return [], []

    try:
        res = subprocess.run(
            ["git", "-C", repo_path, "diff", "--name-status", "-M", old_commit, new_commit],
            capture_output=True,
            text=True,
            check=True,
        )
    except Exception:
        return None

    changed_files: List[str] = []
    deleted_files: List[str] = []

    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("R") and len(parts) >= 3:
            deleted_files.append(parts[1].replace("\\", "/"))
            changed_files.append(parts[2].replace("\\", "/"))
        elif status.startswith("C") and len(parts) >= 3:
            changed_files.append(parts[2].replace("\\", "/"))
        elif status.startswith("D") and len(parts) >= 2:
            deleted_files.append(parts[1].replace("\\", "/"))
        elif len(parts) >= 2:
            changed_files.append(parts[1].replace("\\", "/"))

    return list(dict.fromkeys(changed_files)), list(dict.fromkeys(deleted_files))
