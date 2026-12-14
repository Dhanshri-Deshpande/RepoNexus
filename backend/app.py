import os
import re
import shutil
import subprocess
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine
from db_sync import extract_repo_name, sync_repo_tables
from graph_builder import build_dependency_graph
from impact_analysis import impact_analysis
from models import ChatMessage, RepoFile, Repository
from parser import parse_repository
from repository_manager import clone_repository, delete_repo_folder, get_changed_files

Base.metadata.create_all(bind=engine)
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE repositories ADD COLUMN IF NOT EXISTS project_name VARCHAR"))
    conn.execute(text("ALTER TABLE repositories ADD COLUMN IF NOT EXISTS analysis_snapshot JSON"))
    conn.execute(text("ALTER TABLE repositories ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW()"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        from ai.agent import ensure_llm_ready

        ensure_llm_ready(warm_async=True, pull_if_missing=False)
    except Exception as e:
        print(f"Warning: Could not pre-initialize Ollama LLM: {e}")
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _strip_repo_prefix(file_path: str) -> str:
    return re.sub(r"^repos/\d+/", "", (file_path or "").replace("\\", "/"))


def _serialize_graph_data(graph) -> dict:
    """Serialize a NetworkX DiGraph into Vis.js nodes and edges with import metadata."""
    nodes, edges, node_ids = [], [], {}
    raw_nodes = list(graph.nodes())
    basename_counts = {}
    for node in raw_nodes:
        base = os.path.basename(node)
        basename_counts[base] = basename_counts.get(base, 0) + 1

    for idx, node in enumerate(raw_nodes):
        node_ids[node] = idx + 1
        rel = _strip_repo_prefix(node)
        base = os.path.basename(rel)
        if basename_counts.get(base, 0) > 1:
            parts = rel.split("/")
            label = "/".join(parts[-2:]) if len(parts) >= 2 else rel
        else:
            label = base
        nodes.append({"id": idx + 1, "label": label, "title": rel})

    for source, target, data in graph.edges(data=True):
        from_id = node_ids.get(source)
        to_id = node_ids.get(target)
        import_list = data.get("imports", []) if isinstance(data, dict) else []
        tooltip_lines = [
            f"L{imp['line']}: {imp['statement']}" if imp.get("line") else imp.get("statement", "")
            for imp in import_list
            if imp.get("statement")
        ]
        edges.append({
            "id": f"{from_id}->{to_id}",
            "from": from_id,
            "to": to_id,
            "source_file": _strip_repo_prefix(source),
            "target_file": _strip_repo_prefix(target),
            "imports": import_list,
            "title": "\n".join(tooltip_lines) if tooltip_lines else None,
        })

    return {"nodes": nodes, "edges": edges}


class RepoRequest(BaseModel):
    github_url: str


class ImpactRequest(BaseModel):
    repo_id: int
    target_file: str


class QARequest(BaseModel):
    repo_id: int
    question: str


@app.get("/repos")
def get_all_repos(db: Session = Depends(get_db)):
    repos = db.query(Repository).order_by(Repository.id.desc()).all()
    return [
        {
            "id": r.id,
            "github_url": r.github_url,
            "project_name": r.project_name or extract_repo_name(r.github_url),
            "status": r.status,
            "commit_hash": r.commit_hash,
        }
        for r in repos
    ]


@app.post("/analyze")
def analyze_repo(request: RepoRequest, db: Session = Depends(get_db)):
    # 1. Quickly check GitHub for the latest commit hash before cloning
    remote_hash = None
    try:
        res = subprocess.run(
            ["git", "ls-remote", request.github_url, "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        remote_hash = res.stdout.split()[0]
    except Exception as e:
        print(f"Warning: Could not fetch remote hash. ({e})")

    existing = db.query(Repository).filter(Repository.github_url == request.github_url).first()
    chroma_exists = bool(existing and os.path.exists(os.path.join("chroma_db", f"repo_{existing.id}")))
    has_file_rows = bool(
        existing and db.query(RepoFile.id).filter(RepoFile.repo_id == existing.id).first() is not None
    )
    has_edge_imports = bool(
        existing
        and existing.graph_data
        and (
            not existing.graph_data.get("edges")
            or any("imports" in e for e in existing.graph_data.get("edges", []))
        )
    )

    if (
        existing
        and remote_hash
        and existing.commit_hash == remote_hash
        and chroma_exists
        and has_file_rows
        and existing.health_report is not None
        and has_edge_imports
        and existing.analysis_snapshot is not None
    ):
        return {
            "message": "Repository is already up to date. Using cached analysis.",
            "commit_hash": existing.commit_hash,
            "repo_id": existing.id,
        }

    previous_commit = existing.commit_hash if existing else None

    if existing:
        repo_entry = existing
        repo_entry.status = "processing"
        if not repo_entry.project_name:
            repo_entry.project_name = extract_repo_name(request.github_url)
    else:
        repo_entry = Repository(
            github_url=request.github_url,
            project_name=extract_repo_name(request.github_url),
            status="processing",
        )
        db.add(repo_entry)

    db.commit()
    db.refresh(repo_entry)

    try:
        commit_hash, path = clone_repository(request.github_url, repo_entry.id)
        try:
            changed_files = None
            deleted_files = None
            incremental_info = None

            if previous_commit and chroma_exists:
                diff_result = get_changed_files(path, previous_commit, commit_hash)
                if diff_result is not None:
                    changed_files, deleted_files = diff_result
                    incremental_info = {
                        "incremental": True,
                        "updated_files": changed_files,
                        "deleted_files": deleted_files,
                    }

            # 1. Extract Health Score, Dependency Graph, and Documentation Snapshot
            from doc_generator import extract_analysis_snapshot
            from health_score import calculate_health_score

            health_report = None
            snapshot = None
            try:
                health_report = calculate_health_score(path)
                repo_entry.health_report = health_report

                parsed_files = parse_repository(path)
                graph = build_dependency_graph(parsed_files)
                repo_entry.graph_data = _serialize_graph_data(graph)

                snapshot = extract_analysis_snapshot(path)
                repo_entry.analysis_snapshot = snapshot

                sync_repo_tables(
                    db,
                    repo_entry,
                    snapshot,
                    health_report=health_report,
                    changed_files=changed_files,
                    deleted_files=deleted_files,
                )

                if previous_commit and previous_commit != commit_hash:
                    repo_entry.readme_content = None
            except Exception as e:
                print(f"Warning: Failed to compute metrics/snapshot: {e}")

            # 2. Build or incrementally update RAG Vector Database (with snapshot knowledge docs)
            try:
                from qa_engine import build_vector_store, update_vector_store

                if changed_files is not None and deleted_files is not None:
                    update_vector_store(
                        repo_entry.id,
                        changed_files,
                        deleted_files,
                        snapshot=snapshot,
                        github_url=request.github_url,
                    )
                else:
                    build_vector_store(
                        repo_entry.id,
                        snapshot=snapshot,
                        github_url=request.github_url,
                    )
            except Exception as e:
                print(f"Warning: Failed to build/update vector store: {e}")

            repo_entry.commit_hash = commit_hash
            repo_entry.status = "completed"
            db.commit()
        finally:
            delete_repo_folder(repo_entry.id)

        response_payload = {
            "repo_id": repo_entry.id,
            "commit_hash": commit_hash,
            "message": "Vector database and PostgreSQL metrics stored; cloned files cleaned up.",
        }
        if incremental_info is not None:
            response_payload.update(incremental_info)
        return response_payload
    except Exception as e:
        repo_entry.status = "failed"
        db.commit()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/impact")
def predict_impact(request: ImpactRequest, db: Session = Depends(get_db)):
    repo_entry = db.query(Repository).filter(Repository.id == request.repo_id).first()

    if not repo_entry or not repo_entry.graph_data:
        return {"error": "Repository graph not found in database"}

    import networkx as nx
    graph = nx.DiGraph()

    nodes = repo_entry.graph_data.get("nodes", [])
    edges = repo_entry.graph_data.get("edges", [])

    node_lookup = {}
    for n in nodes:
        node_id = n["id"]
        node_title = n["title"]
        node_lookup[node_id] = node_title
        graph.add_node(node_title)

    for e in edges:
        from_id = e["from"]
        to_id = e["to"]
        if from_id in node_lookup and to_id in node_lookup:
            graph.add_edge(node_lookup[from_id], node_lookup[to_id])

    target_query = request.target_file.strip().replace("\\", "/").lstrip("./")
    target_node = None
    for node in graph.nodes():
        clean_node = _strip_repo_prefix(node)
        if clean_node == target_query or node.replace("\\", "/") == target_query:
            target_node = node
            break
    if not target_node:
        for node in graph.nodes():
            clean_node = _strip_repo_prefix(node)
            if clean_node.endswith("/" + target_query):
                target_node = node
                break
    if not target_node:
        for node in graph.nodes():
            if target_query in node.replace("\\", "/"):
                target_node = node
                break

    if not target_node:
        return {"error": "Target file not found in repository graph"}

    affected_files = [_strip_repo_prefix(f) for f in impact_analysis(graph, target_node)]

    return {
        "target_file": _strip_repo_prefix(target_node),
        "affected_files": affected_files,
        "risk_level": "HIGH" if len(affected_files) > 5 else ("MEDIUM" if len(affected_files) > 2 else "LOW"),
    }


@app.get("/health/{repo_id}")
def get_health_score(repo_id: int, db: Session = Depends(get_db)):
    repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()

    if repo_entry and repo_entry.health_report:
        return repo_entry.health_report

    repo_path = os.path.join("repos", str(repo_id))
    if not os.path.exists(repo_path):
        return {"error": "Repository not found"}

    from health_score import calculate_health_score
    try:
        report = calculate_health_score(repo_path)
        if repo_entry:
            repo_entry.health_report = report
            db.commit()
        return report
    except Exception as e:
        return {"error": str(e)}


@app.get("/graph/{repo_id}")
def get_graph_data(repo_id: int, refresh: bool = False, db: Session = Depends(get_db)):
    repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()

    repo_path = os.path.join("repos", str(repo_id))
    if not os.path.exists(repo_path):
        if not refresh and repo_entry and repo_entry.graph_data:
            return repo_entry.graph_data
        if repo_entry and repo_entry.github_url:
            try:
                _, cloned_path = clone_repository(repo_entry.github_url, repo_id)
                parsed_files = parse_repository(cloned_path)
                graph = build_dependency_graph(parsed_files)

                graph_data = _serialize_graph_data(graph)
                repo_entry.graph_data = graph_data
                db.commit()
                return graph_data
            except Exception as e:
                return {"error": str(e)}
            finally:
                delete_repo_folder(repo_id)
        return {"error": "Repository not found"}

    try:
        parsed_files = parse_repository(repo_path)
        graph = build_dependency_graph(parsed_files)

        graph_data = _serialize_graph_data(graph)
        if repo_entry:
            repo_entry.graph_data = graph_data
            db.commit()
        return graph_data
    except Exception as e:
        return {"error": str(e)}


@app.post("/qa")
def ask_question_api(request: QARequest):
    print(f"\n--- /qa REQUEST RECEIVED ---")
    print(f"repo_id: {request.repo_id}")
    print(f"question: '{request.question}'")
    try:
        from qa_engine import ask_codebase
        response = ask_codebase(request.repo_id, request.question)
        print(f"Response files referenced: {len(response.get('files_referenced', []))}")
        print(f"----------------------------\n")
        return response
    except ImportError as e:
        print(f"Error: {e}")
        return {"error": str(e)}
    except Exception as e:
        print(f"Error: {e}")
        return {"error": f"Failed to query repository: {str(e)}"}


@app.get("/qa/history/{repo_id}")
def get_qa_history(repo_id: int, db: Session = Depends(get_db)):
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.repo_id == repo_id)
        .order_by(ChatMessage.id.asc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": m.id,
            "question": m.question,
            "answer": m.answer,
            "files_referenced": m.files_referenced or [],
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in messages
    ]


@app.get("/generate-docs/{repo_id}")
def generate_docs(repo_id: int, force: bool = False, db: Session = Depends(get_db)):
    repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()

    if not force and repo_entry and repo_entry.readme_content:
        return {"markdown": repo_entry.readme_content}

    repo_path = os.path.join("repos", str(repo_id))
    snapshot = repo_entry.analysis_snapshot if repo_entry else None

    from doc_generator import extract_analysis_snapshot, generate_documentation
    try:
        project_name = extract_repo_name(repo_entry.github_url if repo_entry else None)

        needs_snapshot_refresh = (
            snapshot is None
            or (force and "dependency_versions" not in snapshot.get("intelligence", {}))
        )

        if needs_snapshot_refresh and not os.path.exists(repo_path):
            if not repo_entry or not repo_entry.github_url:
                return {"error": "Repository not found"}
            try:
                _, cloned_path = clone_repository(repo_entry.github_url, repo_id)
                snapshot = extract_analysis_snapshot(cloned_path)
                repo_entry.analysis_snapshot = snapshot
                sync_repo_tables(db, repo_entry, snapshot, health_report=repo_entry.health_report)
                db.commit()
            finally:
                delete_repo_folder(repo_id)
        elif needs_snapshot_refresh and os.path.exists(repo_path):
            snapshot = extract_analysis_snapshot(repo_path)
            if repo_entry:
                repo_entry.analysis_snapshot = snapshot
                sync_repo_tables(db, repo_entry, snapshot, health_report=repo_entry.health_report)
                db.commit()

        markdown_content = generate_documentation(
            repo_path,
            project_name=project_name,
            github_url=repo_entry.github_url if repo_entry else None,
            snapshot=snapshot,
        )

        if repo_entry:
            repo_entry.readme_content = markdown_content
            db.commit()

        return {"markdown": markdown_content}
    except Exception as e:
        return {"error": str(e)}


@app.delete("/cleanup/{repo_id}")
def delete_repository(repo_id: int, db: Session = Depends(get_db)):
    try:
        delete_repo_folder(repo_id)

        from qa_engine import vector_stores
        vector_stores.pop(repo_id, None)

        chroma_path = os.path.join("chroma_db", f"repo_{repo_id}")
        if os.path.exists(chroma_path):
            shutil.rmtree(chroma_path, ignore_errors=True)

        repo_entry = db.query(Repository).filter(Repository.id == repo_id).first()
        if repo_entry:
            db.delete(repo_entry)
            db.commit()

        return {"message": f"Successfully deleted Repo {repo_id} from database and disk!"}
    except Exception as e:
        return {"error": f"Failed to delete files: {str(e)}"}


@app.get("/")
def home():
    return {
        "message": "AI Codebase Digital Twin API Running"
    }
