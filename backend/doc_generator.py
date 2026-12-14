import os
import re
from typing import Any, Dict, List, Optional

from ai.agent import agent
from analyzer.repository_intelligence import extract_intelligence
from graph_builder import build_dependency_graph
from parser import parse_repository


_TECH_CATALOG = {
    "react": ("Frontend Framework", "Component-based UI library"),
    "react-dom": ("Frontend Framework", "React DOM rendering runtime"),
    "next": ("Full-Stack Framework", "React SSR and routing framework"),
    "vue": ("Frontend Framework", "Progressive frontend UI framework"),
    "vite": ("Build Tool & Bundler", "Fast ESM dev server and bundler"),
    "tailwindcss": ("Styling & Design System", "Utility-first CSS framework"),
    "@tailwindcss/vite": ("Styling & Design System", "Tailwind CSS v4 Vite integration"),
    "lucide-react": ("Icons & Visuals", "Clean SVG icon set"),
    "framer-motion": ("UI Animation", "Declarative motion and transitions"),
    "react-markdown": ("Markdown Renderer", "Renders Markdown documentation to React"),
    "remark-gfm": ("Markdown Extensions", "GitHub Flavored Markdown tables and task lists"),
    "mermaid": ("Diagramming", "Renders architecture flowcharts in-browser"),
    "recharts": ("Data Visualization", "Composable React charting library"),
    "vis-network": ("Graph Visualization", "Interactive network topology canvas"),
    "jspdf": ("PDF Generation", "Client-side vector PDF export"),
    "@capacitor/core": ("Mobile Runtime", "Cross-platform native mobile bridge"),
    "@capacitor/android": ("Mobile Runtime", "Native Android runtime container"),
    "express": ("Backend Framework", "Node.js HTTP server and router"),
    "fastapi": ("Backend Framework", "High-performance Python async REST API"),
    "flask": ("Backend Framework", "Lightweight Python WSGI web framework"),
    "django": ("Backend Framework", "Batteries-included Python web framework"),
    "uvicorn": ("ASGI Server", "Lightning-fast ASGI server for FastAPI"),
    "pydantic": ("Data Validation", "Typed request/response schema validation"),
    "sqlalchemy": ("ORM & Database", "Python SQL toolkit and ORM"),
    "psycopg2-binary": ("Database Driver", "PostgreSQL adapter for Python"),
    "chromadb": ("Vector Database", "Persistent vector store for RAG retrieval"),
    "langchain": ("AI / RAG Orchestration", "Document chunking and retrieval pipelines"),
    "langchain-community": ("AI / RAG Integrations", "Community vector stores and loaders"),
    "sentence-transformers": ("Embeddings", "Local semantic embedding models"),
    "networkx": ("Graph Engine", "Directed dependency graph & impact analysis"),
    "gitpython": ("Git Automation", "Programmatic repository cloning & diffing"),
    "requests": ("HTTP Client", "Synchronous HTTP requests client"),
}


def _slugify(title: str) -> str:
    clean = re.sub(r"[^a-z0-9\s-]", "", title.lower()).strip()
    return re.sub(r"\s+", "-", clean)


def _resolve_project_name(
    repo_path: str,
    intelligence: Dict[str, Any],
    explicit_name: Optional[str] = None,
) -> str:
    if explicit_name and explicit_name.strip():
        return explicit_name.strip()

    intel_name = (intelligence.get("project_name") or "").strip()
    dir_name = os.path.basename(os.path.normpath(repo_path))

    if intel_name and not intel_name.isdigit():
        return intel_name
    if dir_name and not dir_name.isdigit():
        return dir_name
    return intel_name or dir_name or "Repository"


def _rel_path(repo_path: str, full_path: str) -> str:
    return os.path.relpath(full_path, repo_path).replace("\\", "/")


def _escape_md_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _extract_html_title(full_path: str) -> Optional[str]:
    try:
        with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
            head = f.read(4096)
        match = re.search(r"<title>(.*?)</title>", head, re.IGNORECASE | re.DOTALL)
        if match:
            return re.sub(r"\s+", " ", match.group(1)).strip()
    except OSError:
        pass
    return None


def _read_head_lines(full_path: str, max_lines: int = 35, max_chars: int = 1000) -> str:
    try:
        with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = []
            for _ in range(max_lines):
                line = f.readline()
                if not line:
                    break
                lines.append(line.rstrip())
        snippet = "\n".join(lines).strip()
        if len(snippet) > max_chars:
            snippet = snippet[:max_chars].rstrip() + "\n..."
        return snippet
    except OSError:
        return ""


def _group_modules(parsed_files: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    groups: Dict[str, List[Dict[str, Any]]] = {
        "Views & UI Pages": [],
        "Components & Widgets": [],
        "Services, Engines & State": [],
        "Backend API & Core Logic": [],
        "Data, Models & Schemas": [],
        "ML, Scripts & Tooling": [],
    }

    for item in parsed_files:
        rel = item["file"].lower()
        base = os.path.basename(rel)
        if any(k in rel for k in ("/views/", "/pages/", "index.html")):
            groups["Views & UI Pages"].append(item)
        elif any(k in rel for k in ("/components/", ".jsx", ".tsx", ".css")):
            groups["Components & Widgets"].append(item)
        elif any(k in rel for k in ("/services/", "/context/", "/utils/", "engine", "agent", "qa_engine", "doc_generator")):
            groups["Services, Engines & State"].append(item)
        elif any(k in rel for k in ("models", "schema", "/data/", "database")):
            groups["Data, Models & Schemas"].append(item)
        elif any(k in rel for k in ("/ml/", "/scripts/", "test_")) or base.endswith((".json", ".md")):
            groups["ML, Scripts & Tooling"].append(item)
        else:
            groups["Backend API & Core Logic"].append(item)

    return {k: v for k, v in groups.items() if v}


def _build_code_digest(
    repo_path: str,
    parsed_files: List[Dict[str, Any]],
    intelligence: Dict[str, Any],
) -> str:
    """Build a compact plain-text digest from parsed symbols, summaries, and key excerpts."""
    summary_lines: List[str] = []

    if intelligence.get("existing_readme_excerpt"):
        summary_lines.append(f"- Existing README summary: {intelligence['existing_readme_excerpt']}")
    elif intelligence.get("description"):
        summary_lines.append(f"- Project description: {intelligence['description']}")

    for item in parsed_files[:20]:
        rel = _rel_path(repo_path, item["file"])
        parts: List[str] = []

        if item.get("summary"):
            parts.append(item["summary"])
        if rel.lower().endswith((".html", ".htm")) and not item.get("summary"):
            title = _extract_html_title(item["file"])
            if title:
                parts.append(f'title "{title}"')
        if item.get("classes"):
            parts.append(f"classes: {', '.join(item['classes'][:5])}")
        if item.get("functions"):
            parts.append(f"functions: {', '.join(item['functions'][:8])}")
        if item.get("imports"):
            parts.append(f"imports: {', '.join(item['imports'][:5])}")

        summary_lines.append(f"- {rel}: {'; '.join(parts)}" if parts else f"- {rel}")

    if intelligence.get("api_endpoints"):
        endpoints = ", ".join(
            f"{ep['method']} {ep['path']}" for ep in intelligence["api_endpoints"][:12]
        )
        summary_lines.append(f"- API endpoints: {endpoints}")

    priority_names = {
        "readme.md", "index.html", "script.js", "app.py", "main.py",
        "server.py", "index.js", "app.jsx", "main.jsx",
    }
    entry_set = set(intelligence.get("entry_points", []))

    def _priority(item: Dict[str, Any]) -> tuple:
        rel = _rel_path(repo_path, item["file"])
        base = os.path.basename(rel).lower()
        is_entry = 0 if (rel in entry_set or base in priority_names) else 1
        is_code = 0 if rel.endswith((".html", ".js", ".jsx", ".ts", ".tsx", ".py")) else 1
        return (is_entry, is_code, len(rel))

    excerpt_blocks: List[str] = []
    for item in sorted(parsed_files, key=_priority)[:5]:
        rel = _rel_path(repo_path, item["file"])
        snippet = _read_head_lines(item["file"], max_lines=35, max_chars=900)
        if snippet:
            excerpt_blocks.append(f"[{rel}]\n{snippet}")

    digest = "Codebase Facts:\n" + ("\n".join(summary_lines) or "- No files parsed")
    if excerpt_blocks:
        digest += "\n\nKey File Excerpts:\n" + "\n\n".join(excerpt_blocks)
    return digest


def extract_analysis_snapshot(repo_path: str) -> Dict[str, Any]:
    """Extract a lightweight JSON-serializable snapshot so docs work after repo cleanup."""
    intelligence = extract_intelligence(repo_path)
    parsed_files = parse_repository(repo_path)
    graph = build_dependency_graph(parsed_files)
    code_digest = _build_code_digest(repo_path, parsed_files, intelligence)

    parsed_summary = [
        {
            "file": _rel_path(repo_path, item["file"]),
            "functions": item.get("functions", []),
            "classes": item.get("classes", []),
            "imports": item.get("imports", []),
            "summary": item.get("summary", ""),
        }
        for item in parsed_files
    ]
    graph_nodes = [_rel_path(repo_path, node) for node in graph.nodes()]
    graph_edges = [[_rel_path(repo_path, src), _rel_path(repo_path, tgt)] for src, tgt in graph.edges()]

    return {
        "schema_version": 2,
        "intelligence": intelligence,
        "parsed_files": parsed_summary,
        "graph_nodes": graph_nodes,
        "graph_edges": graph_edges,
        "code_digest": code_digest,
    }


def _clean_ai_text(text: str, fallback: str, allow_subheadings: bool = False) -> str:
    cleaned = re.sub(r"```[a-zA-Z]*", "", text or "").replace("```", "")
    out_lines: List[str] = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if allow_subheadings and (stripped.startswith("### ") or stripped.startswith("#### ")):
                out_lines.append(line)
            else:
                out_lines.append(stripped.lstrip("# ").strip())
        else:
            out_lines.append(line)
    result = "\n".join(out_lines).strip()
    return result if len(result) > 25 else fallback


def _build_layered_mermaid(
    resolved_name: str,
    intelligence: Dict[str, Any],
    parsed_files: List[Dict[str, Any]],
    graph_nodes: List[str],
    graph_edges: List[List[str]],
) -> str:
    """Build a clean multi-subgraph Mermaid flowchart from real modules and dependency edges."""
    lines = ["```mermaid", "flowchart TD"]

    # If the repo is small (<12 files) with clear dependency edges, show file-level topology inside layers
    groups = _group_modules(parsed_files)
    if len(parsed_files) <= 15 and graph_edges:
        node_ids: Dict[str, str] = {}

        def _nid(name: str) -> str:
            if name not in node_ids:
                node_ids[name] = f"n{len(node_ids)}"
            return node_ids[name]

        lines.append('    User(["User / Client"])')
        entry_points = intelligence.get("entry_points", [])
        if entry_points:
            lines.append(f'    User --> {_nid(entry_points[0])}')

        for idx, (group_name, items) in enumerate(groups.items()):
            safe_sg = f"sg{idx}"
            lines.append(f'    subgraph {safe_sg}["{group_name}"]')
            for item in items[:8]:
                f = item["file"]
                lines.append(f'        {_nid(f)}["{f.replace(chr(34), chr(39))}"]')
            lines.append("    end")

        for src, tgt in graph_edges[:25]:
            lines.append(f"    {_nid(src)} --> {_nid(tgt)}")

        lines.append("```")
        return "\n".join(lines)

    # For larger projects, build a clean architectural layer diagram from real modules
    lines.append(f'    User(["User"]) --> Entry["{resolved_name} Entry Layer"]')

    frontend_items = groups.get("Views & UI Pages", []) + groups.get("Components & Widgets", [])
    service_items = groups.get("Services, Engines & State", [])
    backend_items = groups.get("Backend API & Core Logic", [])
    data_items = groups.get("Data, Models & Schemas", [])

    if frontend_items:
        lines.append('    subgraph Frontend["Presentation & UI Layer"]')
        for i, item in enumerate(frontend_items[:6]):
            lines.append(f'        FE{i}["{os.path.basename(item["file"])}"]')
        lines.append("    end")
        lines.append("    Entry --> FE0")

    if service_items:
        lines.append('    subgraph Services["Application & Intelligence Engines"]')
        for i, item in enumerate(service_items[:6]):
            lines.append(f'        SV{i}["{os.path.basename(item["file"])}"]')
        lines.append("    end")
        if frontend_items:
            lines.append("    FE0 --> SV0")
        else:
            lines.append("    Entry --> SV0")

    if backend_items:
        lines.append('    subgraph Backend["Backend & Routing Layer"]')
        for i, item in enumerate(backend_items[:6]):
            lines.append(f'        BE{i}["{os.path.basename(item["file"])}"]')
        lines.append("    end")
        anchor = "SV0" if service_items else ("FE0" if frontend_items else "Entry")
        lines.append(f"    {anchor} --> BE0")

    db_type = intelligence.get("database", {}).get("type")
    storage = intelligence.get("storage_and_apis", [])
    if data_items or db_type or storage:
        lines.append('    subgraph Storage["Data & Persistence Layer"]')
        if db_type:
            lines.append(f'        DB[("{db_type}")]')
        for i, item in enumerate(data_items[:4]):
            lines.append(f'        DA{i}["{os.path.basename(item["file"])}"]')
        if not db_type and not data_items and storage:
            lines.append(f'        ST[("{storage[0]}")]')
        lines.append("    end")
        src_node = "BE0" if backend_items else ("SV0" if service_items else "Entry")
        tgt_node = "DB" if db_type else ("DA0" if data_items else "ST")
        lines.append(f"    {src_node} --> {tgt_node}")

    lines.append("```")
    return "\n".join(lines)


def _format_ascii_tree(
    project_name: str,
    paths: List[str],
    summary_map: Dict[str, str],
) -> str:
    """Build a GitHub-style ASCII directory tree with inline role annotations."""
    if not paths:
        return "```text\n(No source files detected)\n```"

    tree: Dict[str, Any] = {}
    for p in paths[:120]:
        parts = p.split("/")
        cursor = tree
        for part in parts[:-1]:
            cursor = cursor.setdefault(part, {})
        cursor[parts[-1]] = None

    lines = ["```text", f"{project_name}/"]

    def _walk(node: Dict[str, Any], prefix: str, path_prefix: str) -> None:
        # Sort directories first, then files alphabetically
        entries = sorted(node.items(), key=lambda kv: (kv[1] is None, kv[0].lower()))
        for idx, (name, child) in enumerate(entries):
            is_last = idx == len(entries) - 1
            branch = "└── " if is_last else "├── "
            next_prefix = prefix + ("    " if is_last else "│   ")
            rel = f"{path_prefix}/{name}" if path_prefix else name

            if child is not None:
                lines.append(f"{prefix}{branch}{name}/")
                _walk(child, next_prefix, rel)
            else:
                note = summary_map.get(rel, "")
                lines.append(f"{prefix}{branch}{name}" + (f"  # {note}" if note else ""))

    _walk(tree, "", "")
    if len(paths) > 120:
        lines.append(f"... and {len(paths) - 120} more files")
    lines.append("```")
    return "\n".join(lines)


def _build_tech_stack_table(intelligence: Dict[str, Any]) -> str:
    rows: List[List[str]] = []
    seen = set()
    versions = intelligence.get("dependency_versions", {})

    all_pkgs = (
        intelligence.get("frameworks", [])
        + intelligence.get("dependencies", [])
        + intelligence.get("dev_dependencies", [])
    )

    for raw in all_pkgs:
        key = raw.lower().strip()
        if key in seen:
            continue
        seen.add(key)
        ver = versions.get(raw) or versions.get(key) or "—"
        if key in _TECH_CATALOG:
            cat, desc = _TECH_CATALOG[key]
            rows.append([cat, raw, ver, desc])
        elif raw in intelligence.get("frameworks", []):
            rows.append(["Framework / Library", raw, ver, "Core application dependency"])

    for lang in intelligence.get("languages", []):
        if lang.lower() not in seen:
            rows.append(["Language", lang, "—", "Primary source language"])

    db_type = intelligence.get("database", {}).get("type")
    if db_type:
        rows.append(["Database / Store", db_type, "—", "Data and/or vector persistence"])

    for api in intelligence.get("storage_and_apis", []):
        rows.append(["Browser / Platform API", api, "Native", "Built-in client capability"])

    if not rows:
        return "- Standard source files (no external dependencies detected)"

    table = [
        "| Category | Technology | Version | Description |",
        "| --- | --- | --- | --- |",
    ]
    for cat, tech, ver, desc in rows[:30]:
        table.append(f"| {_escape_md_cell(cat)} | **{_escape_md_cell(tech)}** | `{_escape_md_cell(ver)}` | {_escape_md_cell(desc)} |")
    return "\n".join(table)


def _build_fallback_features(
    intelligence: Dict[str, Any],
    groups: Dict[str, List[Dict[str, Any]]],
) -> str:
    sections: List[str] = []
    idx = 1

    for group_name, items in groups.items():
        bullets = []
        for item in items[:6]:
            funcs = ", ".join(f"`{fn}`" for fn in item.get("functions", [])[:4])
            summary = item.get("summary")
            detail = summary or (f"implements {funcs}" if funcs else "core module")
            bullets.append(f"- **`{item['file']}`**: {detail}")
        sections.append(f"### {idx}. {group_name}\n\n" + "\n".join(bullets))
        idx += 1

    if intelligence.get("features"):
        extra = "\n".join(f"- {f}" for f in intelligence["features"])
        sections.append(f"### {idx}. Detected Platform Capabilities\n\n{extra}")

    return "\n\n".join(sections) if sections else "- Standard source execution"


def generate_documentation(
    repo_path: str,
    project_name: Optional[str] = None,
    github_url: Optional[str] = None,
    snapshot: Optional[Dict[str, Any]] = None,
) -> str:
    """Generate comprehensive SymVella-style Markdown documentation from snapshot or disk."""
    if snapshot is None:
        if not os.path.exists(repo_path):
            return "Error: Repository not found."
        snapshot = extract_analysis_snapshot(repo_path)

    intelligence = snapshot.get("intelligence", {})
    parsed_files = snapshot.get("parsed_files", [])
    graph_nodes = snapshot.get("graph_nodes", [])
    graph_edges = snapshot.get("graph_edges", [])
    code_digest = snapshot.get("code_digest", "")

    resolved_name = _resolve_project_name(repo_path, intelligence, project_name)
    files = intelligence.get("project_structure", [])
    languages = intelligence.get("languages", [])
    frameworks = intelligence.get("frameworks", [])
    libraries = list(dict.fromkeys(intelligence.get("libraries", []) + intelligence.get("dependencies", [])))
    techs = list(dict.fromkeys(frameworks + libraries + languages))
    tech_list = ", ".join(techs[:15]) if techs else "standard project files"

    groups = _group_modules(parsed_files)
    summary_map = {}
    for item in parsed_files:
        if item.get("summary"):
            summary_map[item["file"]] = item["summary"]
        elif item.get("functions"):
            summary_map[item["file"]] = f"Defines {', '.join(item['functions'][:3])}"
        elif item.get("classes"):
            summary_map[item["file"]] = f"Classes: {', '.join(item['classes'][:2])}"

    # 1. Executive Summary (AI Call 1)
    exec_fallback = (
        f"**{resolved_name}** is a software system built with {tech_list} comprising "
        f"{len(files)} source file(s) and {len(graph_edges)} internal module connection(s).\n\n"
        f"{intelligence.get('existing_readme_excerpt') or intelligence.get('description') or 'Review the sections below for a complete breakdown of its modules, system architecture, tech stack, and setup commands.'}"
    )
    exec_prompt = (
        f"Write a 2-paragraph Executive Summary for the software project '{resolved_name}'.\n"
        f"Paragraph 1: What problem space does this software address and what kind of system is it?\n"
        f"Paragraph 2: How does '{resolved_name}' solve it based on its detected stack ({tech_list}) and modules?\n\n"
        f"{code_digest}\n\n"
        f"Rules: Plain English paragraphs only. No JSON, no code blocks, no Markdown headings."
    )
    try:
        exec_raw = agent._generate(
            exec_prompt,
            system="You write executive technical summaries strictly grounded in the supplied codebase facts.",
            num_predict=700,
            timeout=75,
        )
        exec_summary = _clean_ai_text(exec_raw, exec_fallback)
    except Exception:
        exec_summary = exec_fallback

    # 2. Key Features & Capabilities (AI Call 2)
    fallback_features = _build_fallback_features(intelligence, groups)
    group_brief = "\n".join(
        f"- {gname}: {', '.join(it['file'] for it in items[:8])}"
        for gname, items in groups.items()
    )
    features_prompt = (
        f"Write a detailed 'Key Features & Capabilities' breakdown for '{resolved_name}'.\n"
        f"Organize it into 3 to 5 numbered subsections using '### 1. Feature Area' headings and crisp bullet points explaining what each real module/file enables.\n\n"
        f"Detected capabilities: {', '.join(intelligence.get('features', [])) or 'General application features'}\n"
        f"Module groups:\n{group_brief}\n\n"
        f"{code_digest[:2200]}\n\n"
        f"Rules: Only reference real files, functions, and capabilities shown above. Do not invent features. Do not use code blocks."
    )
    try:
        feat_raw = agent._generate(
            features_prompt,
            system="You document software features accurately from real module names and symbols.",
            num_predict=900,
            timeout=75,
        )
        features_body = _clean_ai_text(feat_raw, fallback_features, allow_subheadings=True)
    except Exception:
        features_body = fallback_features

    # 3. Step-by-Step Walkthrough (AI Call 3)
    entry_list = ", ".join(intelligence.get("entry_points", [])[:5]) or "main entry file"
    walkthrough_fallback = (
        f"1. **Launch the Application**: Start from `{entry_list}` following the Quickstart commands above.\n"
        f"2. **Explore Core Modules**: Execution flows across {len(groups)} primary module layer(s).\n"
        f"3. **Inspect Data & Outputs**: Review processed outputs, UI views, or API responses exposed by the project."
    )
    walkthrough_prompt = (
        f"Write a concrete 4-to-5-step numbered User/Developer Walkthrough for '{resolved_name}'.\n"
        f"Entry points: {entry_list}\n"
        f"Module groups:\n{group_brief}\n"
        f"API endpoints: {len(intelligence.get('api_endpoints', []))} route(s)\n\n"
        f"{code_digest[:1800]}\n\n"
        f"Rules: Format as numbered steps (1., 2., 3., ...). Ground every step in real files/routes. No code blocks or top-level headings."
    )
    try:
        walk_raw = agent._generate(
            walkthrough_prompt,
            system="You write clear numbered application walkthroughs based on actual code entry points and modules.",
            num_predict=700,
            timeout=75,
        )
        walkthrough_body = _clean_ai_text(walk_raw, walkthrough_fallback)
    except Exception:
        walkthrough_body = walkthrough_fallback

    # 4. Internal Code Deep Dive (AI Call 4)
    dive_fallback = (
        f"The codebase in **{resolved_name}** connects {len(parsed_files)} parsed file(s) "
        f"across {len(graph_edges)} dependency edge(s). Review the File & Module Breakdown "
        f"and System Architecture diagram above for exact symbol and import relationships."
    )
    dive_prompt = (
        f"Write 2 plain-English paragraphs explaining how the modules, functions, and data flow "
        f"in '{resolved_name}' interact at runtime.\n\n"
        f"{code_digest}\n\n"
        f"Rules: Describe only behavior supported by the files and symbols above. No code blocks or Markdown headings."
    )
    try:
        dive_raw = agent._generate(
            dive_prompt,
            system="You explain internal software architecture and runtime data flow using only verified symbols.",
            num_predict=700,
            timeout=75,
        )
        dive_body = _clean_ai_text(dive_raw, dive_fallback)
    except Exception:
        dive_body = dive_fallback

    # Build deterministic sections
    section_titles = [
        "Executive Summary",
        "Key Features & Capabilities",
        "System Architecture",
        "Technology Stack",
        "Quickstart Guide (Run Locally)",
        "Step-by-Step Walkthrough",
        "Project Directory Structure",
        "File & Module Breakdown",
    ]
    if intelligence.get("api_endpoints") or intelligence.get("configuration", {}).get("environment_variables"):
        section_titles.append("API Endpoints & Configuration")
    if intelligence.get("deployment"):
        section_titles.append("Deployment & Packaging")
    section_titles.extend([
        "How It Works (Code Deep Dive)",
        "Security, Storage & License",
    ])

    toc_lines = ["## Table of Contents\n"] + [
        f"- [{title}](#{_slugify(title)})" for title in section_titles
    ]

    # Architecture section
    arch = intelligence.get("architecture", {})
    arch_bullets: List[str] = []
    if arch.get("frontend"):
        arch_bullets.append(f"- **Frontend Layer:** {', '.join(arch['frontend'])}")
    if arch.get("backend"):
        arch_bullets.append(f"- **Backend Layer:** {', '.join(arch['backend'])}")
    if arch.get("ai"):
        arch_bullets.append(f"- **AI / Inference Layer:** {', '.join(arch['ai'])}")
    if arch.get("database"):
        arch_bullets.append(f"- **Persistence Layer:** {', '.join(arch['database'])}")
    if intelligence.get("entry_points"):
        arch_bullets.append(f"- **Entry Points:** {', '.join(f'`{ep}`' for ep in intelligence['entry_points'])}")

    arch_section = "## System Architecture\n\n"
    if arch_bullets:
        arch_section += "\n".join(arch_bullets) + "\n\n"
    arch_section += _build_layered_mermaid(resolved_name, intelligence, parsed_files, graph_nodes, graph_edges)

    # Quickstart section
    clone_url = github_url or f"https://github.com/<owner>/{resolved_name}.git"
    has_node = any(os.path.basename(f) == "package.json" for f in files)
    has_python = any(f.endswith(".py") for f in files)
    has_html = any(f.endswith((".html", ".htm")) for f in files)

    prereqs: List[str] = []
    if has_node:
        prereqs.append("- **Node.js** (v18+ recommended) and **npm**")
    if has_python:
        prereqs.append("- **Python** (v3.10+ recommended) and **pip**")
    if not prereqs:
        prereqs.append("- Any modern web browser")

    quickstart_lines = [
        "## Quickstart Guide (Run Locally)\n",
        "### Prerequisites\n",
        "\n".join(prereqs) + "\n",
        "### 1. Clone the Repository\n",
        f"```bash\ngit clone {clone_url}\ncd {resolved_name}\n```\n",
    ]

    step_idx = 2
    if intelligence.get("installation_sources"):
        install_cmds = "\n".join(intelligence["installation_sources"])
        quickstart_lines.append(f"### {step_idx}. Install Dependencies\n")
        quickstart_lines.append(f"```bash\n{install_cmds}\n```\n")
        step_idx += 1
    elif has_node:
        quickstart_lines.append(f"### {step_idx}. Install Dependencies\n")
        quickstart_lines.append("```bash\nnpm install\n```\n")
        step_idx += 1

    env_vars = intelligence.get("configuration", {}).get("environment_variables", [])
    if env_vars:
        quickstart_lines.append(f"### {step_idx}. Configure Environment Variables\n")
        quickstart_lines.append(
            "Create a `.env` file and provide values for: "
            + ", ".join(f"`{ev}`" for ev in env_vars)
            + ".\n"
        )
        step_idx += 1

    quickstart_lines.append(f"### {step_idx}. Launch the Application\n")
    if intelligence.get("usage_sources"):
        quickstart_lines.append("```bash\n" + "\n".join(intelligence["usage_sources"][:4]) + "\n```\n")
    elif has_html and not has_python and not has_node:
        html_entry = next((f for f in files if os.path.basename(f) == "index.html"), files[0])
        quickstart_lines.append(f"Open `{html_entry}` directly in your web browser (no local server required).\n")
    else:
        quickstart_lines.append("Run the primary entry file listed in the Project Structure section.\n")

    if intelligence.get("scripts"):
        quickstart_lines.append("**Available Package Scripts:**\n")
        quickstart_lines.extend(f"- `{s}`" for s in intelligence["scripts"][:10])

    # File & Module Breakdown table
    breakdown_lines = [
        "## File & Module Breakdown\n",
        "| File | Functions | Classes | Imports |",
        "| --- | --- | --- | --- |",
    ]
    for item in parsed_files[:60]:
        rel = _escape_md_cell(item["file"])
        funcs = _escape_md_cell(", ".join(item.get("functions", [])[:8]) or "—")
        classes = _escape_md_cell(", ".join(item.get("classes", [])[:5]) or "—")
        imports = _escape_md_cell(", ".join(item.get("imports", [])[:8]) or "—")
        breakdown_lines.append(f"| `{rel}` | {funcs} | {classes} | {imports} |")

    # Assemble final document
    sections: List[str] = [
        f"# {resolved_name} — System Documentation",
        "## Executive Summary\n\n" + exec_summary,
        "\n".join(toc_lines),
        "## Key Features & Capabilities\n\n" + features_body,
        arch_section,
        "## Technology Stack\n\n" + _build_tech_stack_table(intelligence),
        "\n".join(quickstart_lines),
        "## Step-by-Step Walkthrough\n\n" + walkthrough_body,
        "## Project Directory Structure\n\n" + _format_ascii_tree(resolved_name, files, summary_map),
        "\n".join(breakdown_lines) if parsed_files else "## File & Module Breakdown\n\n- No parsed source modules.",
    ]

    api_endpoints = intelligence.get("api_endpoints", [])
    config_files = intelligence.get("configuration", {}).get("config_files", [])
    if api_endpoints or env_vars:
        api_cfg = ["## API Endpoints & Configuration\n"]
        if api_endpoints:
            api_cfg.extend([
                "### API Routes\n",
                "| Method | Endpoint | Source File |",
                "| --- | --- | --- |",
            ])
            for ep in sorted(api_endpoints, key=lambda x: (x.get("file", ""), x.get("path", ""))):
                api_cfg.append(
                    f"| `{_escape_md_cell(ep.get('method', ''))}` | `{_escape_md_cell(ep.get('path', ''))}` | `{_escape_md_cell(ep.get('file', ''))}` |"
                )
            api_cfg.append("")
        if config_files:
            api_cfg.append("**Configuration Files:** " + ", ".join(f"`{cf}`" for cf in config_files))
        if env_vars:
            api_cfg.append("**Environment Variables:** " + ", ".join(f"`{ev}`" for ev in env_vars))
        sections.append("\n".join(api_cfg))

    if intelligence.get("deployment"):
        dep_lines = ["## Deployment & Packaging\n"]
        for dep in intelligence["deployment"]:
            dep_lines.append(f"- **{dep}**")
        if any("Capacitor" in d or "Android" in d for d in intelligence["deployment"]):
            dep_lines.append("\n```bash\nnpm run build\nnpx cap sync android\nnpx cap open android\n```")
        if any("Docker" in d for d in intelligence["deployment"]):
            dep_lines.append("\n```bash\ndocker build -t app .\ndocker run -p 8080:8080 app\n```")
        sections.append("\n".join(dep_lines))

    sections.append("## How It Works (Code Deep Dive)\n\n" + dive_body)

    sec_lines = ["## Security, Storage & License\n"]
    storage_apis = intelligence.get("storage_and_apis", [])
    db_type = intelligence.get("database", {}).get("type")
    if storage_apis:
        sec_lines.append(f"- **Client-Side Storage & APIs:** {', '.join(storage_apis)}")
    if db_type:
        sec_lines.append(f"- **Backend / Vector Storage:** {db_type}")
    if env_vars:
        sec_lines.append(f"- **Secrets & Configuration:** Managed via environment variables ({', '.join(f'`{e}`' for e in env_vars)}).")
    sec_lines.append(f"- **License:** {intelligence.get('license') or 'No LICENSE file detected in repository.'}")
    sections.append("\n".join(sec_lines))

    return "\n\n".join(sections) + "\n"
