import os
from typing import Dict, List, Optional

from models import RepoEndpoint, RepoFile, Repository


def extract_repo_name(github_url: Optional[str]) -> Optional[str]:
    if not github_url:
        return None
    name = github_url.strip().rstrip("/").split("/")[-1].removesuffix(".git")
    return name or None


def sync_repo_tables(
    db,
    repo_entry: Repository,
    snapshot: Optional[Dict],
    health_report: Optional[Dict] = None,
    changed_files: Optional[List[str]] = None,
    deleted_files: Optional[List[str]] = None,
) -> None:
    """Sync structured RepoFile and RepoEndpoint rows in PostgreSQL from snapshot & hotspots."""
    if not repo_entry or not snapshot:
        return

    if not repo_entry.project_name:
        repo_entry.project_name = extract_repo_name(repo_entry.github_url)

    intel = snapshot.get("intelligence", {})
    parsed_files = snapshot.get("parsed_files", [])
    report = health_report or repo_entry.health_report or {}

    hotspot_map: Dict[str, Dict] = {}
    for h in report.get("hotspots", []) or []:
        fp = (h.get("file") or "").replace("\\", "/")
        if fp:
            hotspot_map[fp] = h

    parsed_by_path: Dict[str, Dict] = {}
    for item in parsed_files:
        fp = item["file"].replace("\\", "/")
        parsed_by_path[fp] = item

    # Ensure every file in intelligence["project_structure"] is represented in repo_files
    all_paths = list(dict.fromkeys(
        list(parsed_by_path.keys()) + [p.replace("\\", "/") for p in intel.get("project_structure", [])]
    ))

    has_existing_rows = db.query(RepoFile.id).filter(RepoFile.repo_id == repo_entry.id).first() is not None
    is_incremental = (
        has_existing_rows
        and changed_files is not None
        and deleted_files is not None
    )

    if is_incremental:
        stale_set = {p.replace("\\", "/") for p in (changed_files + deleted_files)}
        if stale_set:
            db.query(RepoFile).filter(
                RepoFile.repo_id == repo_entry.id,
                RepoFile.file_path.in_(list(stale_set)),
            ).delete(synchronize_session=False)

        target_paths = [p for p in all_paths if p in stale_set and p not in set(deleted_files)]
    else:
        db.query(RepoFile).filter(RepoFile.repo_id == repo_entry.id).delete(synchronize_session=False)
        target_paths = all_paths

    for fp in target_paths:
        parsed = parsed_by_path.get(fp, {})
        hotspot = hotspot_map.get(fp, {})
        ext = os.path.splitext(fp)[1].lower() or None
        db.add(RepoFile(
            repo_id=repo_entry.id,
            file_path=fp,
            extension=ext,
            summary=parsed.get("summary") or "",
            functions=parsed.get("functions", []),
            classes=parsed.get("classes", []),
            imports=parsed.get("imports", []),
            risk_score=int(hotspot.get("risk_score", 0) or 0),
            risk_level=hotspot.get("risk_level", "LOW"),
            changes_count=int(hotspot.get("changes", 0) or 0),
        ))

    # Sync API endpoints cleanly
    db.query(RepoEndpoint).filter(RepoEndpoint.repo_id == repo_entry.id).delete(synchronize_session=False)
    for ep in intel.get("api_endpoints", []):
        db.add(RepoEndpoint(
            repo_id=repo_entry.id,
            method=ep.get("method", "GET"),
            path=ep.get("path", ""),
            file_path=(ep.get("file") or "").replace("\\", "/"),
        ))
