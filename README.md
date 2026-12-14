<div align="center">

![RepoNexus Header](docs/header-banner.svg)

# RepoNexus

**AI Codebase Digital Twin & Repository Intelligence Platform**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19.2-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-8.3-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-336791?style=for-the-badge&logo=postgresql&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-Qwen2.5--Coder_7B-10B981?style=for-the-badge)

</div>

---

## Executive Summary

**RepoNexus** is a full-stack repository intelligence and architecture analysis platform built to eliminate the slow, error-prone process of manually onboarding onto unfamiliar codebases. Instead of reading dozens of files to trace module imports, spot high-churn bug hotspots, or figure out what changing a core file might break, developers can paste any public GitHub URL and extract a complete structural, historical, and semantic "Digital Twin" of the repository.

Under the hood, RepoNexus combines deterministic static analysis (Python `ast`, multi-language regex parsing, NetworkX dependency graphs, and Git commit-history mining) with local vector search (ChromaDB + HuggingFace `all-MiniLM-L6-v2`) and self-hosted LLM inference via **Ollama (`qwen2.5-coder:7b`)**. Every metric, dependency graph, relational file inventory, and documentation snapshot is persisted in **PostgreSQL**, temporary cloned source folders are automatically cleaned up after indexing, incremental re-scans process only changed commits, and everything runs locally with zero external API keys or token limits.

---

## Table of Contents

- [Key Features & Capabilities](#key-features--capabilities)
- [System Architecture](#system-architecture)
- [Core Algorithms & Scoring Formulas](#core-algorithms--scoring-formulas)
- [End-to-End Execution Flow](#end-to-end-execution-flow)
- [Technology Stack](#technology-stack)
- [Database & Vector Storage Schema](#database--vector-storage-schema)
- [Project Directory Structure](#project-directory-structure)
- [API Reference](#api-reference)
- [Quickstart Guide (Run Locally)](#quickstart-guide-run-locally)
- [Step-by-Step User Walkthrough](#step-by-step-user-walkthrough)

---

## Key Features & Capabilities

### 1. Codebase Health & Git Hotspot Risk Scoring
- Computes an overall **0–100 Codebase Health Score** visualized via a radial gauge and category progress bars (`Architecture`, `Maintainability`, `Code Quality`, `Security`, `Dependencies`).
- Mines up to **500 commits** of Git history (`risk_analysis.py`) to detect high-churn, multi-author, and bugfix-heavy files, flagging them as `HIGH`, `MEDIUM`, or `LOW` risk hotspots.

### 2. Interactive Digital Twin Dependency Graph
- Parses source files across **Python, JavaScript, TypeScript, JSX/TSX, HTML, Java, Kotlin, C, and C++** (`parser.py`).
- Resolves Python module imports, JS/TS ES `import` / `require()` paths, and HTML `<script src>` / `<link href="*.css">` links into a directed **NetworkX `DiGraph`** (`graph_builder.py`).
- Renders an interactive top-down hierarchical graph (`vis-network`) in `App.jsx` with automatic fallback to force-directed physics layout when cyclic imports are detected.

### 3. Blast Radius Impact Predictor
- Accepts any filename (e.g., `app.py`, `optimizer.py`) and computes all direct and transitive upstream files that depend on it using `nx.ancestors()` (`impact_analysis.py`).
- Classifies change blast radius as `LOW`, `MEDIUM`, or `HIGH` and displays every affected relative file path directly in the dashboard card.

### 4. AI Codebase Q&A (`Aegis AI`)
- Combines deterministic PostgreSQL lookups (exact file counts, API route listings, health/hotspot summaries, and tech stack facts) with hybrid ChromaDB retrieval (named-file extraction + typo-expanded keyword scoring + `all-MiniLM-L6-v2` cosine similarity search).
- Sends structured repository facts and file-tagged code chunks to local Ollama (`qwen2.5-coder:7b`) with repetition-loop detection (`_is_repetitive`) and artifact grounding validation (`_is_ungrounded`).
- Persists conversation history in PostgreSQL (`chat_messages`) and browser `localStorage`.

### 5. Hybrid AI Architecture Documentation Generator
- Uses a **Python-first, LLM-prose** architecture (`doc_generator.py`) so structural sections never suffer from small-model formatting errors or hallucinated JSON:
  - **Deterministic Python Sections:** Title, Table of Contents with working section anchors, layered multi-subgraph Mermaid `flowchart TD` diagram, Technology Stack table, Quickstart Guide (`git clone`), ASCII Project Directory Tree with inline module summaries, File & Module Breakdown table, API Endpoints & Configuration tables, Deployment guides (Docker / Capacitor), and Security/Storage/License summary.
  - **Focused LLM Prose:** Calls `qwen2.5-coder:7b` only for concise plain-English paragraphs (**Executive Summary**, **Key Features & Capabilities**, **Step-by-Step Walkthrough**, and **Code Deep Dive**) grounded in a compact plain-text code digest, with automatic deterministic fallbacks if Ollama is offline.
- Frontend (`App.jsx` + `MermaidChart.jsx`) renders GFM tables, lists, dark-themed Mermaid SVGs, **Copy**, **Download `.md`**, and **Expand / Collapse** controls.

### 6. Smart Caching, Incremental Re-Analysis & Automatic Cleanup
- Checks GitHub's latest `HEAD` hash with `git ls-remote` before cloning and skips cloning completely when the repository is already up to date across PostgreSQL and ChromaDB.
- When new commits arrive, runs `git diff --name-status -M` (`repository_manager.py`) and updates **only** modified/added/renamed/deleted files in ChromaDB (`update_vector_store`) and PostgreSQL (`sync_repo_tables`).
- Automatically deletes the temporary `backend/repos/<id>` clone directory (handling Windows read-only `.git` packfiles) right after vector indexing and metric extraction complete.

---

## System Architecture

```mermaid
flowchart TD
    User(["Developer Browser"]) --> UI["React 19 + Vite + Tailwind CSS v4 (App.jsx)"]

    subgraph Frontend["Frontend Presentation Layer (frontend/)"]
        UI --> GraphView["Digital Twin Graph (vis-network)"]
        UI --> HealthView["Health & Risk Gauge + Impact Predictor"]
        UI --> ChatView["Aegis AI Codebase Q&A"]
        UI --> DocsView["Markdown + GFM + Mermaid Viewer (MermaidChart.jsx)"]
        UI --> HistoryView["My Analyzed Repos (HistoryTab)"]
    end

    UI <-->|"REST / JSON (127.0.0.1:8000)"| API["FastAPI + Uvicorn Server (app.py)"]

    subgraph Backend["Backend Analysis & Intelligence Pipeline (backend/)"]
        API --> RepoMgr["Git Clone, Diff & Cleanup (repository_manager.py)"]
        API --> Parser["AST & Regex Parser (parser.py)"]
        Parser --> GraphB["Dependency Graph (graph_builder.py)"]
        GraphB --> Impact["Blast Radius (impact_analysis.py)"]
        API --> Health["Health & Git Hotspots (health_score.py + risk_analysis.py)"]
        API --> Sync["Relational Sync (db_sync.py)"]
        API --> QA["Hybrid RAG & Query Router (qa_engine.py)"]
        API --> DocsGen["Hybrid Doc Generator (doc_generator.py + repository_intelligence.py)"]
        QA --> Agent["Local LLM Client (ai/agent.py)"]
        DocsGen --> Agent
    end

    RepoMgr -->|"git ls-remote / clone / diff"| GitHub[("GitHub Repositories")]
    Sync <-->|"SQLAlchemy ORM"| Postgres[("PostgreSQL: digital_twin")]
    API <-->|"Snapshots & Cache"| Postgres
    QA <-->|"MiniLM Embeddings & Search"| Chroma[("ChromaDB: chroma_db/repo_<id>")]
    Agent <-->|"HTTP POST /api/chat"| Ollama["Local Ollama (qwen2.5-coder:7b)"]
```

---

## Core Algorithms & Scoring Formulas

| Module | Algorithm / Method | Exact Implementation Details |
| --- | --- | --- |
| **`parser.py`** | Python AST Walk + Regex Lexing | Uses `ast.parse()` / `ast.walk()` for Python (`Import`, `ImportFrom`, `FunctionDef`, `AsyncFunctionDef`, `ClassDef`, `Call`, `ast.get_docstring()`), and regex extraction for JS/TS/JSX/TSX, HTML (`<script>` / `<link>`), Java/Kotlin, and C/C++. |
| **`graph_builder.py`** | Hash-Map Module Resolution + `nx.DiGraph` | Builds a lookup map from exact filenames and extension-stripped module names, strips query/hash fragments, resolves relative & Python dotted imports, and adds directed edges (`source → target`, excluding self-loops). |
| **`impact_analysis.py`** | Transitive Graph Reachability | Runs `nx.ancestors(graph, target_file)` on the directed dependency graph to collect all direct and indirect upstream dependents. Risk levels: `> 5` files = `HIGH`, `> 2` = `MEDIUM`, else `LOW`. |
| **`risk_analysis.py`** | Git Commit History Hotspot Scoring | Iterates up to `500` commits (`repo.iter_commits(max_count=500)`), tracking changes, distinct authors, and bugfix messages (`fix`, `bug`, `patch`, `issue`, `resolve`, `hotfix`):<br>`risk_score = (changes × 1) + (authors × 2) + (bugfixes × 5)`<br>Levels: `> 50` = `HIGH`, `> 20` = `MEDIUM`, else `LOW`. |
| **`health_score.py`** | Weighted Multi-Factor Scoring | Computes clamped `[0, 100]` scores:<br>• **Architecture (`0.25`)**: `100 - (total_dependencies / max(total_files, 1)) × 5`<br>• **Maintainability (`0.30`)**: `100 - ((high_risk × 5 + medium_risk × 2) / max(total_files, 1) × 10)`<br>• **Code Quality (`0.20`)**: `100 - (total_functions / max(total_files, 1)) × 2`<br>• **Security (`0.15`)**: `85.0` (baseline placeholder)<br>• **Dependencies (`0.10`)**: `90.0` (baseline placeholder) |
| **`qa_engine.py`** | Deterministic Routing + Hybrid RAG | 1. Checks exact PostgreSQL answers first (file counts, endpoints, hotspots, tech stack).<br>2. Expands query typos (`_QUERY_TYPO_EXPANSIONS`).<br>3. Combines named-file lookups, weighted keyword/filename scoring across ChromaDB chunks (`+2` filename, `+1` content, `+3` root `README.md`, `+2` core files), and `all-MiniLM-L6-v2` vector similarity search. |
| **`ai/agent.py`** | Guarded Autoregressive Decoding | Calls Ollama `/api/chat` (`num_ctx=8192`, `temperature=0.2`, `repeat_penalty=1.15`, `repeat_last_n=128`), strips inline `<think>` blocks, checks `_is_repetitive()` and `_is_ungrounded()`, retries once on clean context, and falls back to verified file excerpts if ungrounded. |
| **`doc_generator.py`** | Priority Digest + Recursive DFS Tree | Prioritizes entry points & core source files for plain-text digests, groups modules into architectural layers, builds ASCII trees via recursive DFS (`_format_ascii_tree`), and generates multi-subgraph Mermaid `flowchart TD` diagrams. |

---

## End-to-End Execution Flow

1. **Repository Scan & Incremental Sync (`POST /analyze`)**
   - Frontend submits `{ github_url }` from [`frontend/src/App.jsx`](frontend/src/App.jsx).
   - [`backend/app.py`](backend/app.py) checks the remote `HEAD` commit hash via `git ls-remote`. If the hash matches PostgreSQL and all tables + ChromaDB exist, cached results are returned immediately without cloning.
   - Otherwise, `clone_repository()` clones temporarily into `backend/repos/<id>`.
   - If re-analyzing an updated repo, `get_changed_files()` runs `git diff --name-status -M <old_commit> <new_commit>` to identify added, modified, renamed, and deleted files.
   - Backend computes `health_report`, dependency `graph_data`, and `analysis_snapshot`, syncs PostgreSQL relational tables (`sync_repo_tables`), and builds or incrementally updates `chroma_db/repo_<id>` (`build_vector_store` / `update_vector_store`, including `__repo_overview__`, `__repo_modules__`, and `__repo_endpoints__`).
   - In the `finally` block, `delete_repo_folder()` removes `backend/repos/<id>` from disk.

2. **Dashboard Visualization & Blast Radius (`GET /health/{repo_id}`, `GET /graph/{repo_id}`, `POST /impact`)**
   - Health breakdown, `vis-network` Digital Twin Graph, and `nx.ancestors()` blast radius predictions are served directly from PostgreSQL (with automatic temporary clone fallback if legacy DB rows lack `graph_data`).

3. **Codebase Q&A (`POST /qa`)**
   - `ask_codebase()` ensures the repository snapshot, `repo_files`, `repo_endpoints`, and clean ChromaDB chunks are hydrated, runs deterministic SQL answers or hybrid retrieval + `qwen2.5-coder:7b` inference, and logs each exchange into PostgreSQL `chat_messages`.

4. **Architecture Documentation (`GET /generate-docs/{repo_id}`)**
   - Reads `Repository.analysis_snapshot` from PostgreSQL, generates deterministic Markdown structure + Mermaid diagram + 4 short LLM prose sections, caches `readme_content` in PostgreSQL (bypassed with `?force=true` on **Regenerate Docs**), and renders visually in React.

---

## Technology Stack

### Frontend (`frontend/package.json`)

| Category | Technology | Version | Purpose |
| --- | --- | --- | --- |
| **UI Library** | `react`, `react-dom` | `^19.2.8` | Component-driven dashboard, Q&A, docs viewer, and history UI |
| **Build & Dev Server** | `vite`, `@vitejs/plugin-react` | `^8.3.0` / `^6.1.1` | Fast ESM dev server (`localhost:5173`) and production bundler |
| **Styling** | `tailwindcss`, `@tailwindcss/vite` | `^4.3.3` | Dark-theme design tokens (`@theme` in `src/index.css`) and utility styling |
| **Dependency Graphs** | `vis-network` | `^10.1.2` | Interactive hierarchical & force-directed Digital Twin Graph canvas |
| **Markdown & Tables** | `react-markdown`, `remark-gfm` | `^10.1.0` / `^4.0.0` | Renders generated READMEs, GFM tables, lists, code blocks, and TOC anchors |
| **Diagrams** | `mermaid` | `^11.4.1` | In-browser dark-theme SVG flowchart rendering (`MermaidChart.jsx`) |
| **Motion & Icons** | `framer-motion`, `lucide-react` | `^13.4.0` / `^1.47.0` | Page/card transitions and dashboard iconography |
| **Linting** | `oxlint` | `^1.81.0` | Fast frontend static linting (`npm run lint`) |

### Backend (`backend/requirements.txt` & Runtime)

| Category | Technology | Purpose |
| --- | --- | --- |
| **Runtime & Web API** | Python `3.12`, `fastapi`, `uvicorn`, `pydantic` | REST API server, dependency-injected DB sessions, and schema validation |
| **Relational Database** | PostgreSQL + `sqlalchemy` + `psycopg2-binary` | Stores repositories, file inventories, API endpoints, snapshots, and Q&A history |
| **Git & Graph Analysis** | `gitpython`, `networkx`, Python `ast` | Repo cloning, commit diffs, hotspot mining, AST parsing, and blast radius |
| **Vector DB & Embeddings** | `chromadb`, `langchain`, `langchain-community`, `sentence-transformers` | `RecursiveCharacterTextSplitter`, local `all-MiniLM-L6-v2` embeddings, persistent vector storage |
| **Local LLM Engine** | Ollama (`qwen2.5-coder:7b`) + `requests` | Local `/api/chat` inference for codebase Q&A and documentation prose |

---

## Database & Vector Storage Schema

### PostgreSQL (`digital_twin` — `backend/models.py`)

| Table | Key Columns | Purpose |
| --- | --- | --- |
| **`repositories`** | `id`, `github_url`, `project_name`, `commit_hash`, `status`, `health_report` (`JSON`), `readme_content`, `graph_data` (`JSON`), `analysis_snapshot` (`JSON`), `created_at`, `updated_at` | Master record and cached analysis artifacts per GitHub URL |
| **`repo_files`** | `id`, `repo_id` (FK CASCADE), `file_path`, `extension`, `summary`, `functions` (`JSON`), `classes` (`JSON`), `imports` (`JSON`), `risk_score`, `risk_level`, `changes_count` | Normalized per-file symbols and Git hotspot metrics for fast SQL queries |
| **`repo_endpoints`** | `id`, `repo_id` (FK CASCADE), `method`, `path`, `file_path` | Extracted REST endpoints (`@app.*`, `@router.*`, Express routes) |
| **`chat_messages`** | `id`, `repo_id` (FK CASCADE), `question`, `answer`, `files_referenced` (`JSON`), `created_at` | Persistent Q&A conversation log per repository |

### ChromaDB (`backend/chroma_db/repo_<id>/` — `backend/qa_engine.py`)
- **Code Chunks:** `1000`-character chunks (`200` overlap) prefixed with `[File: <rel_path>]` (skipping lockfiles, `.git`, `node_modules`, `venv`, `dist`, `build`, and `contexa_generated_readme.md`).
- **Synthetic Knowledge Docs:** `__overview_<id>__`, `__modules_<id>__`, and `__endpoints_<id>__` upserted automatically so high-level architecture questions always retrieve repository-wide facts.

---

## Project Directory Structure

```text
RepoNexus/
├── backend/
│   ├── ai/
│   │   └── agent.py                     # Ollama /api/chat client, repetition & grounding guards
│   ├── analyzer/
│   │   └── repository_intelligence.py   # Manifests, tech stack, routes, DB, deployment & README extractor
│   ├── app.py                           # FastAPI application, endpoints, caching & temp repo cleanup
│   ├── create_db.py                     # Creates the PostgreSQL digital_twin database if missing
│   ├── database.py                      # SQLAlchemy PostgreSQL engine & SessionLocal (DATABASE_URL env support)
│   ├── db_sync.py                       # Syncs RepoFile and RepoEndpoint relational tables
│   ├── doc_generator.py                 # Snapshot extractor + hybrid deterministic/LLM README generator
│   ├── graph_builder.py                 # NetworkX DiGraph builder from parsed imports and HTML assets
│   ├── health_score.py                  # Weighted 0-100 codebase health scoring engine
│   ├── impact_analysis.py               # Blast radius calculation using nx.ancestors()
│   ├── main.py                          # Uvicorn launcher (127.0.0.1:8000 with safe reload exclusions)
│   ├── models.py                        # SQLAlchemy ORM models (Repository, RepoFile, RepoEndpoint, ChatMessage)
│   ├── parser.py                        # Multi-language AST (Python) & regex parser + 1-line summaries
│   ├── qa_engine.py                     # ChromaDB chunking, incremental updates, deterministic & hybrid Q&A
│   ├── repository_manager.py            # Git clone, git diff --name-status, and read-only-safe cleanup
│   ├── requirements.txt                 # Python backend dependencies
│   └── risk_analysis.py                 # Git commit history hotspot risk scorer
├── docs/
│   └── header-banner.svg                # Project README header banner image
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   └── MermaidChart.jsx         # Dark-mode Mermaid SVG diagram renderer with code fallback
│   │   ├── App.jsx                      # Main SPA (Home, Dashboard, Graph, Impact, Q&A, Docs, History)
│   │   ├── App.css                      # Component stylesheet
│   │   ├── index.css                    # Tailwind CSS v4 import & @theme dark-emerald palette
│   │   └── main.jsx                     # React root mount
│   ├── index.html                       # HTML entry template ("RepoNexus")
│   ├── package.json                     # Frontend dependencies and Vite scripts
│   └── vite.config.js                   # Vite + React + Tailwind v4 plugin configuration
├── run.bat                              # One-click Windows launcher (setup + backend + frontend)
└── README.md                            # Complete project documentation
```

---

## API Reference

| Method | Endpoint | Parameters / Body | Description |
| --- | --- | --- | --- |
| `GET` | `/` | — | Service status check (`AI Codebase Digital Twin API Running`). |
| `GET` | `/repos` | — | Lists all analyzed repositories ordered newest-first. |
| `POST` | `/analyze` | `{ "github_url": "..." }` | Checks remote commit, clones temporarily, builds/updates ChromaDB & PostgreSQL tables/snapshot, deletes `repos/<id>`. |
| `GET` | `/health/{repo_id}` | `repo_id` (path) | Returns overall health score, 5-category breakdown, stats, and hotspots. |
| `GET` | `/graph/{repo_id}` | `repo_id` (path) | Returns Vis.js `{ nodes, edges }` for the Digital Twin Graph. |
| `POST` | `/impact` | `{ "repo_id": 1, "target_file": "..." }` | Computes upstream dependent files and `LOW`/`MEDIUM`/`HIGH` risk level. |
| `POST` | `/qa` | `{ "repo_id": 1, "question": "..." }` | Answers repository questions using PostgreSQL facts + hybrid ChromaDB + Ollama. |
| `GET` | `/qa/history/{repo_id}` | `repo_id` (path) | Returns up to 50 saved Q&A turns from `chat_messages`. |
| `GET` | `/generate-docs/{repo_id}` | `repo_id` (path), `force` (query, bool) | Returns cached Markdown documentation or regenerates from `analysis_snapshot` when `force=true`. |
| `DELETE` | `/cleanup/{repo_id}` | `repo_id` (path) | Deletes PostgreSQL row (cascading child tables), ChromaDB folder, and any temp files. |

---

## Quickstart Guide (Run Locally)

### Prerequisites
- **Python 3.12+**
- **Node.js 18+** & **npm**
- **Git** installed on `PATH`
- **PostgreSQL** running locally (defaults to `digital_twin` in [`backend/database.py`](backend/database.py), configurable via `DATABASE_URL`)
- **Ollama** installed and running locally at `http://localhost:11434`

### 1. Pull the Local AI Model
```powershell
ollama pull qwen2.5-coder:7b
```
*(Recommended for 8 GB+ GPU VRAM / 16–24 GB RAM. You can override the model or Ollama host anytime with `AI_MODEL` and `OLLAMA_BASE_URL` environment variables.)*

### 2. Quick Launch (Windows)
Run [`run.bat`](run.bat) from the project root to automatically start Ollama (if installed), ensure `qwen2.5-coder:7b` is available and preloaded, verify/install dependencies, ensure the `digital_twin` PostgreSQL database exists, and launch both the backend and frontend servers—no need to run the LLM separately:
```powershell
.\run.bat
```
- Backend API: **`http://127.0.0.1:8000`**
- React Frontend: **`http://localhost:5173`**
- Local LLM: Automatically started and warmed in the background by Ollama (`AI_MODEL` / `OLLAMA_BASE_URL` supported)

### 3. Manual Setup (Backend & Frontend)

#### Start the Backend Server (`backend/`)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# Optional: override PostgreSQL connection if not using local defaults
# $env:DATABASE_URL="postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/digital_twin"

# Create PostgreSQL database (if it doesn't exist yet) and start FastAPI
python create_db.py
python main.py
```
Backend runs at **`http://127.0.0.1:8000`**. On startup, SQLAlchemy automatically creates all required tables (`repositories`, `repo_files`, `repo_endpoints`, `chat_messages`).

#### Start the Frontend App (`frontend/`)
Open a second terminal:
```powershell
cd frontend
npm install
npm run dev
```
Frontend runs at **`http://localhost:5173`**.

Optional build and lint commands:
```powershell
npm run build     # Build production bundle
npm run preview   # Preview production bundle
npm run lint      # Run oxlint checks
```

---

## Step-by-Step User Walkthrough

1. **Open the App:** Visit `http://localhost:5173` and click **Start Analyzing** (or **Launch Analyzer**).
2. **Scan a Repository:** Paste any public GitHub URL (e.g., `https://github.com/user/project`) into the top input bar and click **Scan**.
3. **Inspect Health & Dependency Topology:** View the **Codebase Health** circular score and category bars alongside the interactive **Digital Twin Graph** showing how files import and load one another.
4. **Check Change Blast Radius:** In **Impact Predictor**, type any filename (e.g., `app.py` or `optimizer.py`) and press `Enter` or **Go** to see the risk level and all affected dependent files.
5. **Ask Aegis AI:** Use **AI Codebase Q&A** to ask questions about file counts, API endpoints, tech stack, risk hotspots, or how specific modules work.
6. **Generate & Export Architecture Docs:** Click **Generate Docs** (or **Regenerate Docs**) to build complete Markdown documentation with rendered Mermaid flowcharts, ASCII directory trees, and module tables—then **Copy**, **Download `.md`**, or **Expand** the reader.
7. **Revisit or Clean Up Repos:** Switch to **My Analyzed Repos** to reload previously scanned repositories from PostgreSQL or delete them cleanly from disk and database.
