import os
import re
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple

# Try importing RAG dependencies
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_community.vectorstores import Chroma
    from langchain_huggingface import HuggingFaceEmbeddings
    RAG_AVAILABLE = True
except ImportError:
    RAG_AVAILABLE = False

vector_stores = {}

embeddings = None
if RAG_AVAILABLE:
    embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

_VALID_EXTENSIONS = ('.py', '.js', '.jsx', '.ts', '.tsx', '.html', '.css', '.json', '.md')
_IGNORED_PARTS = {'.git', 'node_modules', 'venv', '.venv', '__pycache__', 'dist', 'build'}
_IGNORED_FILES = {'contexa_generated_readme.md', 'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml'}

_QUERY_TYPO_EXPANSIONS = {
    "quary": "query queries",
    "quaries": "queries query",
    "qury": "query queries",
    "sytem": "system",
    "systm": "system",
    "discrption": "description overview summary",
    "discription": "description overview summary",
    "descrption": "description overview summary",
    "architecure": "architecture structure flow",
    "structre": "structure directory files",
    "funtions": "functions methods",
    "endpints": "endpoints routes api",
    "endponts": "endpoints routes api",
    "suport": "support supported",
    "langauge": "language languages",
    "databse": "database db schema models",
    "teck": "tech technology stack",
    "teckstack": "tech stack dependencies frameworks",
}


def _is_valid_source(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    parts = set(norm.split("/"))
    if parts & _IGNORED_PARTS:
        return False
    basename = os.path.basename(norm)
    if basename in _IGNORED_FILES:
        return False
    return basename.endswith(_VALID_EXTENSIONS)


def _chunk_files(
    repo_path: str,
    rel_paths: Optional[Iterable[str]] = None,
) -> Tuple[List[str], List[dict]]:
    documents = []

    if rel_paths is None:
        for root, dirs, files in os.walk(repo_path):
            dirs[:] = [d for d in dirs if d not in _IGNORED_PARTS]
            for file in files:
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, repo_path).replace("\\", "/")
                if _is_valid_source(rel_path):
                    try:
                        with open(full_path, "r", encoding="utf-8") as f:
                            documents.append({"text": f.read(), "source": rel_path})
                    except Exception:
                        pass
    else:
        for rel_path in rel_paths:
            norm_rel = rel_path.replace("\\", "/")
            if not _is_valid_source(norm_rel):
                continue
            full_path = os.path.join(repo_path, norm_rel)
            if not os.path.isfile(full_path):
                continue
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    documents.append({"text": f.read(), "source": norm_rel})
            except Exception:
                pass

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
    )

    chunks: List[str] = []
    metadatas: List[dict] = []
    for doc in documents:
        splits = text_splitter.split_text(doc["text"])
        for split in splits:
            chunks.append(f"[File: {doc['source']}]\n{split}")
            metadatas.append({"source": doc["source"]})

    return chunks, metadatas


def _delete_sources_from_collection(vectorstore, repo_id: int, rel_paths: Iterable[str]) -> None:
    for rel_path in rel_paths:
        norm = rel_path.replace("\\", "/")
        candidates = {
            norm,
            f"repos/{repo_id}/{norm}",
            os.path.join("repos", str(repo_id), norm),
        }
        for source_val in candidates:
            try:
                res = vectorstore._collection.get(where={"source": source_val}, include=[])
                ids = res.get("ids") or []
                if ids:
                    vectorstore._collection.delete(ids=ids)
            except Exception:
                pass


def _purge_ignored_chunks(vectorstore, repo_id: int) -> None:
    """Clean any legacy lockfile or self-generated README chunks from existing ChromaDB."""
    for ignored in _IGNORED_FILES:
        _delete_sources_from_collection(vectorstore, repo_id, [ignored])
    try:
        meta_res = vectorstore._collection.get(include=["metadatas"])
        bad_ids = []
        for cid, meta in zip(meta_res.get("ids") or [], meta_res.get("metadatas") or []):
            src = ((meta or {}).get("source") or "").replace("\\", "/")
            if os.path.basename(src) in _IGNORED_FILES:
                bad_ids.append(cid)
        if bad_ids:
            vectorstore._collection.delete(ids=bad_ids)
    except Exception:
        pass


def upsert_knowledge_docs(vectorstore, repo_id: int, snapshot: Dict, github_url: Optional[str] = None) -> None:
    """Store structured overview/module/endpoint summary docs inside ChromaDB for high-level RAG."""
    if not vectorstore or not snapshot:
        return

    intel = snapshot.get("intelligence", {})
    parsed_files = snapshot.get("parsed_files", [])
    repo_name = (github_url or "").strip().rstrip("/").split("/")[-1].removesuffix(".git") or intel.get("project_name") or f"repo_{repo_id}"

    overview_parts = [
        f"Repository Overview for {repo_name} ({github_url or ''})",
        f"Languages: {', '.join(intel.get('languages', [])) or 'Unknown'}",
        f"Frameworks & Libraries: {', '.join(intel.get('frameworks', [])) or 'None'}",
        f"Dependencies: {', '.join(intel.get('dependencies', [])[:25]) or 'None'}",
        f"Database: {intel.get('database', {}).get('type') or 'None'}",
        f"Capabilities: {', '.join(intel.get('features', [])) or 'Standard application'}",
        f"Entry Points: {', '.join(intel.get('entry_points', [])) or 'None'}",
        f"Total Files: {len(intel.get('project_structure', []))}",
    ]
    if intel.get("existing_readme_text"):
        overview_parts.append(f"README Details:\n{intel['existing_readme_text'][:2000]}")
    elif intel.get("existing_readme_excerpt"):
        overview_parts.append(f"README Summary: {intel['existing_readme_excerpt']}")
    elif intel.get("description"):
        overview_parts.append(f"Description: {intel['description']}")

    module_lines = [f"Modules & Functions in {repo_name}:"]
    for item in parsed_files[:40]:
        parts = []
        if item.get("summary"):
            parts.append(item["summary"])
        if item.get("classes"):
            parts.append(f"classes: {', '.join(item['classes'][:5])}")
        if item.get("functions"):
            parts.append(f"functions: {', '.join(item['functions'][:10])}")
        if item.get("imports"):
            parts.append(f"imports: {', '.join(item['imports'][:6])}")
        module_lines.append(f"- {item['file']}: {'; '.join(parts)}" if parts else f"- {item['file']}")

    endpoints = intel.get("api_endpoints", [])
    endpoint_lines = [f"Supported API Endpoints in {repo_name} ({len(endpoints)} total):"]
    if endpoints:
        for ep in endpoints[:40]:
            endpoint_lines.append(f"- {ep.get('method')} {ep.get('path')} (in {ep.get('file')})")
    else:
        endpoint_lines.append("- No REST API route decorators detected.")

    docs_to_upsert = [
        (f"__overview_{repo_id}__", "\n".join(overview_parts), {"source": "__repo_overview__"}),
        (f"__modules_{repo_id}__", "\n".join(module_lines)[:3500], {"source": "__repo_modules__"}),
        (f"__endpoints_{repo_id}__", "\n".join(endpoint_lines), {"source": "__repo_endpoints__"}),
    ]

    try:
        vectorstore.add_texts(
            texts=[d[1] for d in docs_to_upsert],
            metadatas=[d[2] for d in docs_to_upsert],
            ids=[d[0] for d in docs_to_upsert],
        )
    except Exception:
        pass


def build_vector_store(repo_id: int, snapshot: Optional[Dict] = None, github_url: Optional[str] = None):
    """Build or rebuild the ChromaDB vector store for a repository."""
    if not RAG_AVAILABLE:
        raise ImportError("RAG dependencies are not installed. Run: pip install langchain chromadb sentence-transformers")

    repo_path = os.path.join("repos", str(repo_id))
    if not os.path.exists(repo_path):
        raise ValueError("Repository not found.")

    print(f"Building RAG database for Repo {repo_id}...")
    chunks, metadatas = _chunk_files(repo_path)

    persist_dir = os.path.join("chroma_db", f"repo_{repo_id}")
    os.makedirs(persist_dir, exist_ok=True)

    vectorstore = Chroma(persist_directory=persist_dir, embedding_function=embeddings)
    try:
        existing_ids = vectorstore._collection.get(include=[]).get("ids") or []
        if existing_ids:
            vectorstore._collection.delete(ids=existing_ids)
    except Exception:
        pass

    if chunks:
        vectorstore.add_texts(texts=chunks, metadatas=metadatas)

    if snapshot:
        upsert_knowledge_docs(vectorstore, repo_id, snapshot, github_url=github_url)

    vectorstore.persist()
    vector_stores[repo_id] = vectorstore
    print(f"Stored {len(chunks)} chunks in Persistent Vector DB!")
    return vectorstore


def update_vector_store(
    repo_id: int,
    changed_files: List[str],
    deleted_files: List[str],
    snapshot: Optional[Dict] = None,
    github_url: Optional[str] = None,
):
    """Incrementally update ChromaDB with only newly committed/changed/deleted files."""
    if not RAG_AVAILABLE:
        raise ImportError("RAG dependencies are not installed. Run: pip install langchain chromadb sentence-transformers")

    persist_dir = os.path.join("chroma_db", f"repo_{repo_id}")
    if not os.path.exists(persist_dir):
        return build_vector_store(repo_id, snapshot=snapshot, github_url=github_url)

    repo_path = os.path.join("repos", str(repo_id))
    if not os.path.exists(repo_path):
        raise ValueError("Repository not found.")

    vectorstore = Chroma(persist_directory=persist_dir, embedding_function=embeddings)
    _purge_ignored_chunks(vectorstore, repo_id)

    stale_paths = set(changed_files) | set(deleted_files)
    if stale_paths:
        _delete_sources_from_collection(vectorstore, repo_id, stale_paths)

    chunks, metadatas = _chunk_files(repo_path, rel_paths=changed_files)
    if chunks:
        vectorstore.add_texts(texts=chunks, metadatas=metadatas)

    if snapshot:
        upsert_knowledge_docs(vectorstore, repo_id, snapshot, github_url=github_url)

    vectorstore.persist()
    vector_stores[repo_id] = vectorstore
    print(
        f"Incrementally updated Vector DB for Repo {repo_id}: "
        f"{len(changed_files)} changed/added file(s), {len(deleted_files)} deleted file(s), {len(chunks)} new chunk(s)."
    )
    return vectorstore


def _normalize_repo_rel_path(path: str, repo_id: int) -> str:
    norm = (path or "").replace("\\", "/").lstrip("./")
    prefix = f"repos/{repo_id}/"
    if norm.startswith(prefix):
        norm = norm[len(prefix):]
    return norm


def _expand_search_query(question: str) -> Tuple[str, List[str]]:
    tokens = re.findall(r"[a-zA-Z0-9_.-]+", question.lower())
    expanded_terms: List[str] = []
    for tok in tokens:
        expanded_terms.append(tok)
        if tok in _QUERY_TYPO_EXPANSIONS:
            expanded_terms.extend(_QUERY_TYPO_EXPANSIONS[tok].split())

    keywords = [t for t in dict.fromkeys(expanded_terms) if len(t) >= 3 and t not in {
        "the", "this", "that", "what", "how", "many", "give", "about", "does", "with", "from", "are", "for", "and", "in"
    }]
    return " ".join(dict.fromkeys(expanded_terms)), keywords


def _has_legacy_chunks(vectorstore, repo_id: int) -> bool:
    """Detect if ChromaDB still holds pre-upgrade chunks lacking [File: ...] prefixes."""
    if vectorstore is None:
        return False
    try:
        sample = vectorstore._collection.get(limit=5, include=["documents", "metadatas"])
        for doc_text, meta in zip(sample.get("documents") or [], sample.get("metadatas") or []):
            src = ((meta or {}).get("source") or "").replace("\\", "/")
            if src.startswith("__"):
                continue
            if f"repos/{repo_id}/" in src or (doc_text and not doc_text.startswith("[File: ")):
                return True
    except Exception:
        pass
    return False


def _ensure_repo_hydrated(db, repo_entry, repo_id: int, vectorstore) -> Dict:
    """Ensure snapshot, relational tables (RepoFile/RepoEndpoint), and clean ChromaDB docs exist."""
    from db_sync import sync_repo_tables
    from models import RepoFile

    snapshot = repo_entry.analysis_snapshot if repo_entry else None
    needs_snapshot = not (
        snapshot
        and snapshot.get("schema_version") == 2
        and "parsed_files" in snapshot
        and "existing_readme_text" in snapshot.get("intelligence", {})
    )
    needs_rechunk = needs_snapshot or _has_legacy_chunks(vectorstore, repo_id)

    if (needs_snapshot or needs_rechunk) and repo_entry and repo_entry.github_url:
        try:
            from doc_generator import extract_analysis_snapshot
            from health_score import calculate_health_score
            from repository_manager import clone_repository, delete_repo_folder

            repo_path = os.path.join("repos", str(repo_id))
            cloned_here = False
            if not os.path.exists(repo_path):
                _, repo_path = clone_repository(repo_entry.github_url, repo_id)
                cloned_here = True
            try:
                if needs_snapshot:
                    snapshot = extract_analysis_snapshot(repo_path)
                    repo_entry.analysis_snapshot = snapshot
                    if not repo_entry.health_report or "hotspots" not in repo_entry.health_report:
                        repo_entry.health_report = calculate_health_score(repo_path)
                    db.commit()

                if vectorstore is not None and needs_rechunk:
                    chunks, metadatas = _chunk_files(repo_path)
                    existing_ids = vectorstore._collection.get(include=[]).get("ids") or []
                    if existing_ids:
                        vectorstore._collection.delete(ids=existing_ids)
                    if chunks:
                        vectorstore.add_texts(texts=chunks, metadatas=metadatas)
                    if snapshot:
                        upsert_knowledge_docs(vectorstore, repo_id, snapshot, github_url=repo_entry.github_url)
                    vectorstore.persist()
            finally:
                if cloned_here:
                    delete_repo_folder(repo_id)
        except Exception as e:
            print(f"[QA Hydration Error] repo_id={repo_id}: {e}")
            snapshot = snapshot or {}

    has_file_rows = db.query(RepoFile.id).filter(RepoFile.repo_id == repo_id).first() is not None
    if snapshot and (not has_file_rows or needs_snapshot):
        sync_repo_tables(db, repo_entry, snapshot, health_report=repo_entry.health_report)
        db.commit()

    if vectorstore is not None and snapshot:
        try:
            existing = vectorstore._collection.get(ids=[f"__overview_{repo_id}__"], include=[])
            if needs_snapshot or not existing.get("ids"):
                _purge_ignored_chunks(vectorstore, repo_id)
                upsert_knowledge_docs(vectorstore, repo_id, snapshot, github_url=repo_entry.github_url)
        except Exception:
            pass

    return snapshot or {}


def _build_fact_sheet_from_db(
    db,
    repo_id: int,
    question: str,
    vectorstore,
) -> Tuple[str, List[str], List[str], Dict]:
    """Build balanced structured repository facts + grounding metadata without cutting off modules."""
    from models import RepoEndpoint, RepoFile, Repository

    repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo_entry:
        return "", [], [], {}

    snapshot = _ensure_repo_hydrated(db, repo_entry, repo_id, vectorstore)
    file_rows = db.query(RepoFile).filter(RepoFile.repo_id == repo_id).order_by(RepoFile.file_path).all()
    endpoint_rows = db.query(RepoEndpoint).filter(RepoEndpoint.repo_id == repo_id).all()

    all_files = [r.file_path for r in file_rows]
    if not all_files and vectorstore is not None:
        try:
            meta_res = vectorstore._collection.get(include=["metadatas"])
            seen = set()
            for m in meta_res.get("metadatas") or []:
                src = _normalize_repo_rel_path((m or {}).get("source", ""), repo_id)
                if src and src not in seen and not src.startswith("__") and os.path.basename(src) not in _IGNORED_FILES:
                    seen.add(src)
                    all_files.append(src)
            all_files.sort()
        except Exception:
            pass

    intel = snapshot.get("intelligence", {}) if isinstance(snapshot, dict) else {}
    repo_name = repo_entry.project_name or (repo_entry.github_url or "").strip().rstrip("/").split("/")[-1].removesuffix(".git")

    # 1. Core Header (~450 chars)
    header_lines: List[str] = [f"Project Name: {repo_name} ({repo_entry.github_url or ''})"]
    ext_counts = Counter(os.path.splitext(f)[1].lower() or "(no ext)" for f in all_files)
    if all_files:
        breakdown = ", ".join(f"{ext}: {cnt}" for ext, cnt in ext_counts.most_common(10))
        header_lines.append(f"Total Files: {len(all_files)} ({breakdown})")
    if intel.get("languages"):
        header_lines.append(f"Languages: {', '.join(intel['languages'])}")
    if intel.get("frameworks"):
        header_lines.append(f"Frameworks & Libraries: {', '.join(intel['frameworks'])}")
    if intel.get("dependencies"):
        header_lines.append(f"Dependencies: {', '.join(intel['dependencies'][:20])}")
    if intel.get("database", {}).get("type"):
        header_lines.append(f"Database: {intel['database']['type']}")
    if intel.get("entry_points"):
        header_lines.append(f"Entry Points: {', '.join(intel['entry_points'][:8])}")
    if intel.get("features"):
        header_lines.append(f"Capabilities: {', '.join(intel['features'][:8])}")

    # 2. Endpoints (~500 chars)
    endpoint_block = ""
    if endpoint_rows:
        eps = ", ".join(f"{e.method} {e.path} ({e.file_path})" for e in endpoint_rows[:18])
        endpoint_block = f"API Endpoints ({len(endpoint_rows)} total): {eps}"[:500]

    # 3. Modules & Functions (~1400 chars, code/doc files prioritized ahead of CSV/JSON assets)
    q_lower = question.lower()
    mentioned_files: List[str] = []
    for r in file_rows:
        base = os.path.basename(r.file_path).lower()
        if base in q_lower or r.file_path.lower() in q_lower:
            mentioned_files.append(r.file_path)

    def _module_priority(r) -> tuple:
        fp = r.file_path.lower()
        is_mentioned = 0 if r.file_path in mentioned_files else 1
        has_symbols = 0 if (r.functions or r.classes or r.summary) else 1
        is_code = 0 if fp.endswith((".py", ".js", ".jsx", ".ts", ".tsx", ".html")) else 1
        return (is_mentioned, has_symbols, is_code, len(fp))

    prioritized_rows = sorted(file_rows, key=_module_priority)
    module_lines: List[str] = []
    if prioritized_rows:
        module_lines.append("Key Modules & Functions:")
        for r in prioritized_rows[:22]:
            parts = []
            if r.summary:
                parts.append(r.summary)
            if r.classes:
                parts.append(f"classes [{', '.join(r.classes[:4])}]")
            if r.functions:
                parts.append(f"functions [{', '.join(r.functions[:8])}]")
            if parts:
                module_lines.append(f"- {r.file_path}: {'; '.join(parts)}")
    module_block = "\n".join(module_lines)[:1400]

    # 4. README summary (~1800 chars so syntax/query sections after Overview are included)
    readme_block = ""
    if intel.get("existing_readme_text"):
        readme_block = "Project README Details:\n" + intel["existing_readme_text"][:1800]
    elif intel.get("existing_readme_excerpt"):
        readme_block = "Project README Summary: " + intel["existing_readme_excerpt"][:700]
    elif intel.get("description"):
        readme_block = "Description: " + intel["description"][:400]

    sections = ["\n".join(header_lines)]
    if endpoint_block:
        sections.append(endpoint_block)
    if module_block:
        sections.append(module_block)
    if readme_block:
        sections.append(readme_block)

    code_first_files = [
        r.file_path for r in sorted(file_rows, key=_module_priority)
    ] or all_files

    grounding_meta = {
        "repo_name": repo_name,
        "languages": [l.lower() for l in intel.get("languages", [])],
        "frameworks": [f.lower() for f in intel.get("frameworks", [])],
        "dependencies": [d.lower() for d in intel.get("dependencies", [])],
        "files": code_first_files,
        "functions": [fn for r in prioritized_rows for fn in (r.functions or [])],
        "classes": [cl for r in prioritized_rows for cl in (r.classes or [])],
    }

    return "\n\n".join(sections).strip(), all_files, mentioned_files, grounding_meta


def _try_deterministic_answer(db, repo_id: int, question: str, all_files: List[str], grounding_meta: Dict) -> Optional[dict]:
    """Answer unambiguous factual questions directly from PostgreSQL without LLM guesswork."""
    from models import RepoEndpoint, RepoFile, Repository

    q = question.lower().strip()

    # 1. Exact file counts
    asks_count = bool(re.search(r"\b(how many|count|number of|total)\b", q))
    asks_files = bool(re.search(r"\b(files?|scripts?|modules?)\b", q)) or any(
        kw in q for kw in (".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".json", ".md")
    )
    if asks_count and asks_files and all_files:
        ext_aliases = [
            ((".py",), ("python", ".py", "py ")),
            ((".js",), ("javascript", ".js", "js ")),
            ((".jsx", ".tsx"), ("jsx", "tsx", "react component")),
            ((".ts", ".tsx"), ("typescript", ".ts")),
            ((".html", ".htm"), ("html", ".html")),
            ((".css",), ("css", ".css")),
            ((".json",), ("json", ".json")),
            ((".md",), ("markdown", "readme", ".md")),
        ]
        matched_exts = None
        label = "repository"
        for exts, keywords in ext_aliases:
            if any(kw in q for kw in keywords):
                matched_exts = exts
                label = f"`{' / '.join(exts)}`"
                break

        if matched_exts:
            filtered = [f for f in all_files if f.lower().endswith(matched_exts)]
            file_list_md = "\n".join(f"- `{f}`" for f in filtered[:50])
            if len(filtered) > 50:
                file_list_md += f"\n- ... and {len(filtered) - 50} more"
            answer = (
                f"There are **{len(filtered)}** {label} file(s) in this repository"
                + (f":\n\n{file_list_md}" if filtered else ".")
            )
            return {
                "question": question,
                "answer": answer,
                "context_used": f"PostgreSQL repo_files count ({len(all_files)} total files).",
                "files_referenced": filtered[:20],
            }

        ext_counts = Counter(os.path.splitext(f)[1].lower() or "(no ext)" for f in all_files)
        summary_bullets = "\n".join(f"- `{ext}`: **{cnt}**" for ext, cnt in ext_counts.most_common(15))
        return {
            "question": question,
            "answer": f"There are **{len(all_files)}** total tracked file(s) in this repository:\n\n{summary_bullets}",
            "context_used": f"PostgreSQL repo_files count ({len(all_files)} total files).",
            "files_referenced": all_files[:20],
        }

    # 2. Exact API endpoint count/list
    asks_endpoints = bool(re.search(r"\b(endpoints?|routes?|api routes?|apis)\b", q))
    if asks_endpoints and (asks_count or re.search(r"\b(what|which|list|show|all)\b", q)):
        endpoints = db.query(RepoEndpoint).filter(RepoEndpoint.repo_id == repo_id).all()
        if endpoints:
            ep_lines = "\n".join(f"- `{e.method} {e.path}` (in `{e.file_path}`)" for e in endpoints)
            return {
                "question": question,
                "answer": f"This repository defines **{len(endpoints)}** API endpoint(s):\n\n{ep_lines}",
                "context_used": "PostgreSQL repo_endpoints table.",
                "files_referenced": list({e.file_path for e in endpoints}),
            }

    # 3. Direct health/hotspot lookup
    if re.search(r"\b(health score|risk hotspots?|high risk files?|most changed files?)\b", q):
        repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()
        hot_rows = (
            db.query(RepoFile)
            .filter(RepoFile.repo_id == repo_id, RepoFile.risk_score > 0)
            .order_by(RepoFile.risk_score.desc())
            .limit(10)
            .all()
        )
        if repo_entry and repo_entry.health_report:
            hr = repo_entry.health_report
            parts = [f"**Overall Health Score:** {hr.get('overall_score', '?')}/100"]
            if hr.get("breakdown"):
                parts.append(
                    "**Breakdown:** "
                    + ", ".join(f"{k}: {v}/100" for k, v in hr["breakdown"].items())
                )
            if hot_rows:
                parts.append(
                    "**Top Git Hotspots:**\n"
                    + "\n".join(
                        f"- `{r.file_path}` — **{r.risk_level}** (score `{r.risk_score}`, {r.changes_count} commits)"
                        for r in hot_rows
                    )
                )
            return {
                "question": question,
                "answer": "\n\n".join(parts),
                "context_used": "PostgreSQL health_report and repo_files hotspots.",
                "files_referenced": [r.file_path for r in hot_rows],
            }

    # 4. Direct tech stack / dependencies lookup
    if re.search(r"\b(tech\s*stack|teck\s*stack|technologies|frameworks?|libraries|dependencies)\b", q) and re.search(r"\b(what|which|list|use|used|show)\b", q):
        repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()
        intel = (repo_entry.analysis_snapshot or {}).get("intelligence", {}) if repo_entry else {}
        if intel:
            parts = []
            if intel.get("languages"):
                parts.append(f"**Languages:** {', '.join(intel['languages'])}")
            if intel.get("frameworks"):
                parts.append(f"**Frameworks & Key Libraries:** {', '.join(intel['frameworks'])}")
            if intel.get("dependencies"):
                parts.append(f"**Dependencies:** {', '.join(f'`{d}`' for d in intel['dependencies'][:30])}")
            if intel.get("database", {}).get("type"):
                parts.append(f"**Database:** {intel['database']['type']}")
            if parts:
                return {
                    "question": question,
                    "answer": "\n\n".join(parts),
                    "context_used": "PostgreSQL analysis_snapshot intelligence.",
                    "files_referenced": intel.get("configuration", {}).get("config_files", [])[:10],
                }

    return None


def _hybrid_retrieve_chunks(
    vectorstore,
    repo_id: int,
    search_query: str,
    keywords: List[str],
    mentioned_files: List[str],
    limit: int = 6,
) -> List[Dict[str, str]]:
    """Combine mentioned-file chunks, core code/README keyword matches, and vector search."""
    retrieved: List[Dict[str, str]] = []
    seen_texts = set()

    # 1. Exact chunks from files explicitly named in the user's question (up to 2 slots)
    for mf in mentioned_files[:2]:
        for candidate in (mf, f"repos/{repo_id}/{mf}"):
            try:
                res = vectorstore._collection.get(where={"source": candidate}, limit=2)
                for doc_text in res.get("documents") or []:
                    if doc_text and doc_text not in seen_texts and len(retrieved) < 2:
                        seen_texts.add(doc_text)
                        retrieved.append({"text": doc_text[:900], "source": mf})
            except Exception:
                pass

    # 2. Keyword + core source file + root README scan across stored chunks (up to 3 slots)
    keyword_slots = min(3, limit - len(retrieved))
    if keyword_slots > 0:
        try:
            all_data = vectorstore._collection.get(include=["documents", "metadatas"])
            docs_all = all_data.get("documents") or []
            metas_all = all_data.get("metadatas") or []
            scored: List[Tuple[int, str, str]] = []

            for doc_text, meta in zip(docs_all, metas_all):
                if not doc_text:
                    continue
                src = _normalize_repo_rel_path((meta or {}).get("source", "Unknown"), repo_id)
                src_lower = src.lower()
                if os.path.basename(src) in _IGNORED_FILES or src.startswith("__"):
                    continue
                # Deprioritize CRA boilerplate README
                if src_lower == "frontend/readme.md" or "getting started with create react app" in doc_text.lower():
                    continue

                haystack = (src + "\n" + doc_text).lower()
                score = sum(2 if kw in src_lower else 1 for kw in keywords if kw in haystack)

                # Boost root README.md and core logic files (parser, executor, engine, app, main, server)
                if src_lower == "readme.md":
                    score += 3
                if any(core in src_lower for core in ("parser", "executor", "engine", "optimizer", "main.", "app.", "server.", "router", "handler")):
                    score += 2
                if src_lower.endswith((".py", ".js", ".jsx", ".ts", ".tsx")):
                    score += 1

                if score > 0:
                    scored.append((score, src, doc_text))

            scored.sort(key=lambda x: x[0], reverse=True)
            added = 0
            for _, src, doc_text in scored:
                if doc_text not in seen_texts:
                    seen_texts.add(doc_text)
                    retrieved.append({"text": doc_text[:900], "source": src})
                    added += 1
                    if added >= keyword_slots:
                        break
        except Exception:
            pass

    # 3. Always run vector similarity search to fill remaining slots (and pull additional relevant chunks)
    if len(retrieved) < limit:
        try:
            sem_docs = vectorstore.similarity_search(search_query, k=limit + 4)
            for doc in sem_docs:
                src = _normalize_repo_rel_path(doc.metadata.get("source", "Unknown"), repo_id)
                if os.path.basename(src) in _IGNORED_FILES:
                    continue
                if src.lower() == "frontend/readme.md":
                    continue
                if doc.page_content not in seen_texts:
                    seen_texts.add(doc.page_content)
                    retrieved.append({"text": doc.page_content[:900], "source": src})
                if len(retrieved) >= limit:
                    break
        except Exception:
            pass

    return retrieved[:limit]


def ask_codebase(repo_id: int, question: str):
    """Query PostgreSQL structured facts + ChromaDB hybrid retrieval and answer with the AI agent."""
    from database import SessionLocal
    from models import ChatMessage

    persist_dir = os.path.join("chroma_db", f"repo_{repo_id}")
    if not os.path.exists(persist_dir):
        raise ValueError("RAG Database not found for this repo. Build it first.")

    vectorstore = Chroma(persist_directory=persist_dir, embedding_function=embeddings)

    db = SessionLocal()
    try:
        repo_overview, all_files, mentioned_files, grounding_meta = _build_fact_sheet_from_db(
            db, repo_id, question, vectorstore
        )

        deterministic = _try_deterministic_answer(db, repo_id, question, all_files, grounding_meta)
        if deterministic is not None:
            response = deterministic
        else:
            search_query, keywords = _expand_search_query(question)
            retrieved_chunks = _hybrid_retrieve_chunks(
                vectorstore,
                repo_id=repo_id,
                search_query=search_query,
                keywords=keywords,
                mentioned_files=mentioned_files,
                limit=6,
            )
            print(
                f"[QA Debug] repo_id={repo_id} total_files={len(all_files)} "
                f"overview_len={len(repo_overview)} sources={[c['source'] for c in retrieved_chunks]}"
            )

            from ai.agent import agent
            response = agent.answer_question(
                question,
                retrieved_chunks,
                repo_overview=repo_overview,
                grounding_meta=grounding_meta,
            )

        try:
            db.add(ChatMessage(
                repo_id=repo_id,
                question=question,
                answer=response.get("answer", ""),
                files_referenced=response.get("files_referenced", []),
            ))
            db.commit()
        except Exception:
            db.rollback()

        return response
    finally:
        db.close()
