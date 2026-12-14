import json
import os
import re
from typing import Dict, Any, List


def _is_ignored(path: str) -> bool:
    ignored_patterns = [
        '.git', 'node_modules', 'venv', '.venv', '__pycache__',
        'dist', 'build', 'target', 'coverage', '.cache',
        'contexa_generated_readme.md', 'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml'
    ]
    for pattern in ignored_patterns:
        if pattern in path:
            return True
    return False


_PACKAGE_FRAMEWORK_MAP = {
    'react': 'React',
    'next': 'Next.js',
    'vue': 'Vue',
    '@angular/core': 'Angular',
    'express': 'Express',
    'tailwindcss': '@tailwindcss/vite',
    '@tailwindcss/vite': 'Tailwind CSS',
    'vite': 'Vite',
    'lucide-react': 'Lucide React',
    'jspdf': 'jsPDF',
    'recharts': 'Recharts',
    'mermaid': 'Mermaid',
    'vis-network': 'vis-network',
    'framer-motion': 'Framer Motion',
    '@capacitor/core': 'Capacitor',
    '@capacitor/android': 'Capacitor Android',
    'fastapi': 'FastAPI',
    'flask': 'Flask',
    'django': 'Django',
    'sqlalchemy': 'SQLAlchemy',
    'uvicorn': 'Uvicorn',
    'chromadb': 'ChromaDB',
    'langchain': 'LangChain',
    'networkx': 'NetworkX',
    'sentence-transformers': 'SentenceTransformers',
}


def extract_intelligence(repo_path: str) -> Dict[str, Any]:
    intelligence: Dict[str, Any] = {
        "project_name": os.path.basename(repo_path.rstrip(os.sep)),
        "description": "",
        "existing_readme_excerpt": "",
        "existing_readme_text": "",
        "languages": [],
        "frameworks": [],
        "libraries": [],
        "dependencies": [],
        "dev_dependencies": [],
        "dependency_versions": {},
        "entry_points": [],
        "project_structure": [],
        "important_files": [],
        "api_endpoints": [],
        "database": {
            "type": "",
            "models": []
        },
        "configuration": {
            "environment_variables": [],
            "config_files": []
        },
        "scripts": [],
        "architecture": {
            "frontend": [],
            "backend": [],
            "database": [],
            "ai": [],
            "external_services": []
        },
        "features": [],
        "installation_sources": [],
        "usage_sources": [],
        "deployment": [],
        "storage_and_apis": [],
        "license": ""
    }

    extensions = set()
    files_list: List[str] = []

    config_file_names = {
        'package.json', 'requirements.txt', 'pyproject.toml', 'Pipfile',
        'pom.xml', 'build.gradle', 'Cargo.toml', 'go.mod', 'Dockerfile',
        'docker-compose.yml', '.env.example', 'vite.config.js', 'vite.config.ts',
        'next.config.js', 'tsconfig.json', 'capacitor.config.json', 'capacitor.config.ts',
        'README.md', 'readme.md', 'LICENSE', 'LICENSE.md'
    }

    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if not _is_ignored(d)]

        if 'android' in dirs:
            intelligence["deployment"].append("Android (Capacitor / Gradle)")
        if 'ios' in dirs:
            intelligence["deployment"].append("iOS (Capacitor / Xcode)")

        for file in files:
            if file.endswith(('.pyc', '.exe', '.dll', '.so', '.bin', '.png', '.jpg', '.jpeg', '.gif', '.mp4', '.ico', '.svg', '.woff', '.woff2')):
                continue

            full_path = os.path.join(root, file)
            if _is_ignored(full_path):
                continue

            rel_path = os.path.relpath(full_path, repo_path).replace("\\", "/")
            files_list.append(rel_path)

            ext = os.path.splitext(file)[1].lower()
            if ext:
                extensions.add(ext)

            if file in config_file_names or file.startswith('.env'):
                intelligence["configuration"]["config_files"].append(rel_path)
                try:
                    with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()

                    if file == 'package.json':
                        data = json.loads(content)
                        if data.get("name") and not intelligence["project_name"]:
                            intelligence["project_name"] = data["name"]
                        elif data.get("name") and intelligence["project_name"].isdigit():
                            intelligence["project_name"] = data["name"]
                        if data.get("description") and not intelligence["description"]:
                            intelligence["description"] = data["description"]
                        if isinstance(data.get("dependencies"), dict):
                            for dep, ver in data["dependencies"].items():
                                intelligence["dependencies"].append(dep)
                                intelligence["libraries"].append(dep)
                                intelligence["dependency_versions"][dep] = str(ver)
                                mapped = _PACKAGE_FRAMEWORK_MAP.get(dep.lower())
                                if mapped and mapped not in intelligence["frameworks"]:
                                    intelligence["frameworks"].append(mapped)
                        if isinstance(data.get("devDependencies"), dict):
                            for dep, ver in data["devDependencies"].items():
                                intelligence["dev_dependencies"].append(dep)
                                intelligence["dependency_versions"][dep] = str(ver)
                                mapped = _PACKAGE_FRAMEWORK_MAP.get(dep.lower())
                                if mapped and mapped not in intelligence["frameworks"]:
                                    intelligence["frameworks"].append(mapped)
                        if isinstance(data.get("scripts"), dict):
                            intelligence["scripts"].extend([f"{k}: {v}" for k, v in data["scripts"].items()])
                            for k in data["scripts"].keys():
                                if k in ['start', 'dev', 'build', 'preview']:
                                    intelligence["usage_sources"].append(f"npm run {k}")
                        intelligence["installation_sources"].append("npm install")

                    elif file == 'requirements.txt':
                        deps = []
                        for line in content.splitlines():
                            clean = line.strip()
                            if not clean or clean.startswith('#'):
                                continue
                            pkg = re.split(r'[=<>!~\[;]', clean)[0].strip()
                            if pkg:
                                deps.append(pkg)
                                mapped = _PACKAGE_FRAMEWORK_MAP.get(pkg.lower())
                                if mapped and mapped not in intelligence["frameworks"]:
                                    intelligence["frameworks"].append(mapped)
                        intelligence["dependencies"].extend(deps)
                        intelligence["libraries"].extend(deps)
                        intelligence["installation_sources"].append("pip install -r requirements.txt")

                    elif file == 'Dockerfile':
                        intelligence["installation_sources"].append("docker build -t app .")
                        intelligence["usage_sources"].append("docker run -p 8080:8080 app")
                        intelligence["deployment"].append("Docker Container")

                    elif file == 'docker-compose.yml':
                        intelligence["deployment"].append("Docker Compose")

                    elif file.startswith('capacitor.config'):
                        intelligence["deployment"].append("Capacitor Mobile Build (npx cap sync android)")

                    elif file.startswith('.env'):
                        vars_found = re.findall(r'^([A-Z0-9_]+)=', content, re.MULTILINE)
                        intelligence["configuration"]["environment_variables"].extend(vars_found)

                    elif file.lower() == 'readme.md' and rel_path.count('/') == 0:
                        cleaned_readme = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', content)
                        intelligence["existing_readme_text"] = cleaned_readme.strip()[:3500]
                        paragraphs = [
                            line.strip() for line in cleaned_readme.splitlines()
                            if line.strip() and not line.strip().startswith('#') and not line.strip().startswith('```')
                        ]
                        if paragraphs:
                            intelligence["existing_readme_excerpt"] = " ".join(paragraphs[:4])[:600]

                    elif file.upper().startswith('LICENSE'):
                        first_lines = " ".join(content.splitlines()[:5])
                        if "MIT" in first_lines:
                            intelligence["license"] = "MIT License"
                        elif "Apache" in first_lines:
                            intelligence["license"] = "Apache-2.0 License"
                        elif "GNU" in first_lines or "GPL" in first_lines:
                            intelligence["license"] = "GPL License"
                        else:
                            intelligence["license"] = "Custom License (see LICENSE file)"
                except Exception:
                    pass

    lang_map = {
        '.py': 'Python', '.js': 'JavaScript', '.ts': 'TypeScript',
        '.jsx': 'React / JSX', '.tsx': 'React / TSX', '.java': 'Java',
        '.c': 'C', '.cpp': 'C++', '.h': 'C/C++ Header',
        '.go': 'Go', '.rs': 'Rust', '.rb': 'Ruby', '.php': 'PHP',
        '.html': 'HTML', '.css': 'CSS'
    }
    intelligence["languages"] = sorted(list(set([lang_map[ext] for ext in extensions if ext in lang_map])))
    intelligence["project_structure"] = sorted(files_list)[:200]

    for rel_path in files_list:
        full_path = os.path.join(repo_path, rel_path)
        filename = os.path.basename(rel_path)

        if filename in ['main.py', 'app.py', 'server.py', 'index.js', 'main.jsx', 'main.tsx', 'App.jsx', 'App.tsx', 'manage.py', 'index.html']:
            intelligence["entry_points"].append(rel_path)
            if filename.endswith('.py'):
                intelligence["usage_sources"].append(f"python {rel_path}")
            elif filename.endswith('.js') and 'src/' not in rel_path:
                intelligence["usage_sources"].append(f"node {rel_path}")

        if filename.endswith(('.py', '.js', '.ts', '.jsx', '.tsx', '.html')):
            try:
                with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                if filename.endswith('.html') and not intelligence["description"]:
                    m = re.search(r'<title>(.*?)</title>', content, re.IGNORECASE | re.DOTALL)
                    if m:
                        intelligence["description"] = re.sub(r'\s+', ' ', m.group(1)).strip()

                api_routes = re.findall(r'@(?:app|router)\.(get|post|put|delete|patch)\([\'"]([^\'"]+)[\'"]', content)
                for method, route in api_routes:
                    intelligence["api_endpoints"].append({"method": method.upper(), "path": route, "file": rel_path})

                express_routes = re.findall(r'(?:app|router)\.(get|post|put|delete|patch)\([\'"]([^\'"]+)[\'"]', content)
                for method, route in express_routes:
                    intelligence["api_endpoints"].append({"method": method.upper(), "path": route, "file": rel_path})

                db_keywords = ['SQLAlchemy', 'pymongo', 'psycopg2', 'mongoose', 'sqlite3', 'redis', 'ChromaDB', 'chromadb']
                for kw in db_keywords:
                    if kw.lower() in content.lower():
                        intelligence["database"]["type"] += kw + " "

                fw_keywords = {'FastAPI', 'Flask', 'Django', 'React', 'Next.js', 'Vue', 'Express', 'Angular'}
                for kw in fw_keywords:
                    if kw.lower() in content.lower() and kw not in intelligence["frameworks"]:
                        intelligence["frameworks"].append(kw)

                lower = content.lower()
                if re.search(r'\bnetworkx\b', lower):
                    intelligence["features"].append("Dependency Graph & Structural Analysis")
                if re.search(r'\b(chromadb|vectorstore|similarity_search)\b', lower):
                    intelligence["features"].append("Retrieval-Augmented Generation (RAG) & Vector Search")
                if re.search(r'\b(openai|ollama|langchain|qwen|gemini|gnani|anthropic)\b', lower):
                    intelligence["features"].append("AI / LLM Integration")
                if re.search(r'\b(jwt|passport|otp|authenticate|oauth)\b', lower):
                    intelligence["features"].append("Authentication & Session Management")
                if re.search(r'\bjspdf\b', lower):
                    intelligence["features"].append("Programmatic Client-Side PDF Report Generation")
                if re.search(r'\b(recharts|vis-network|visnetwork)\b', lower):
                    intelligence["features"].append("Interactive Data Visualization & Charts")
                if re.search(r'\b(audiocontext|webkitaudiocontext)\b', lower):
                    intelligence["features"].append("Web Audio API Sound Synthesis")
                    intelligence["storage_and_apis"].append("Web Audio API")
                if 'navigator.geolocation' in lower:
                    intelligence["features"].append("Browser Geolocation Routing")
                    intelligence["storage_and_apis"].append("Navigator Geolocation API")
                if re.search(r'\b(speechrecognition|speechsynthesis)\b', lower):
                    intelligence["features"].append("Voice Input & Speech Synthesis")
                    intelligence["storage_and_apis"].append("Web Speech API")
                if re.search(r'\b(localstorage|sessionstorage)\b', lower):
                    intelligence["storage_and_apis"].append("Browser LocalStorage / SessionStorage")
            except Exception:
                pass

    intelligence["api_endpoints"] = [dict(t) for t in {tuple(d.items()) for d in intelligence["api_endpoints"]}]
    intelligence["features"] = list(dict.fromkeys(intelligence["features"]))
    intelligence["dependencies"] = list(dict.fromkeys(intelligence["dependencies"]))
    intelligence["dev_dependencies"] = list(dict.fromkeys(intelligence["dev_dependencies"]))
    intelligence["libraries"] = list(dict.fromkeys(intelligence["libraries"]))
    intelligence["frameworks"] = list(dict.fromkeys(intelligence["frameworks"]))
    intelligence["entry_points"] = list(dict.fromkeys(intelligence["entry_points"]))
    intelligence["usage_sources"] = list(dict.fromkeys(intelligence["usage_sources"]))
    intelligence["installation_sources"] = list(dict.fromkeys(intelligence["installation_sources"]))
    intelligence["deployment"] = list(dict.fromkeys(intelligence["deployment"]))
    intelligence["storage_and_apis"] = list(dict.fromkeys(intelligence["storage_and_apis"]))
    intelligence["configuration"]["config_files"] = list(dict.fromkeys(intelligence["configuration"]["config_files"]))
    intelligence["configuration"]["environment_variables"] = list(dict.fromkeys(intelligence["configuration"]["environment_variables"]))
    intelligence["database"]["type"] = ", ".join(list(dict.fromkeys(intelligence["database"]["type"].split())))

    if 'React' in intelligence["frameworks"] or any(f.endswith(('.jsx', '.tsx')) for f in files_list):
        intelligence["architecture"]["frontend"].append("React SPA")
    elif any(f.endswith(('.html', '.htm')) for f in files_list):
        intelligence["architecture"]["frontend"].append("Static Web UI (HTML/CSS/JS)")
    if any(fw in intelligence["frameworks"] for fw in ('FastAPI', 'Flask', 'Django', 'Express')):
        intelligence["architecture"]["backend"].append("API Backend Server")
    if intelligence["database"]["type"]:
        intelligence["architecture"]["database"].append(intelligence["database"]["type"])
    if any('AI' in feat or 'RAG' in feat for feat in intelligence["features"]):
        intelligence["architecture"]["ai"].append("AI / RAG Inference Pipeline")

    return intelligence
