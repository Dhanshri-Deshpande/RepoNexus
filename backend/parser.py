import ast
import os
import re


def _extract_summary(file_path, source_code):
    """Extract a concise 1-line summary from module docstrings, leading comments, or HTML titles."""
    try:
        if file_path.endswith('.py'):
            tree = ast.parse(source_code)
            doc = ast.get_docstring(tree)
            if doc:
                return doc.splitlines()[0].strip()[:100]
        elif file_path.endswith(('.html', '.htm')):
            match = re.search(r"<title>(.*?)</title>", source_code, re.IGNORECASE | re.DOTALL)
            if match:
                return f'HTML page: "{re.sub(r"\\s+", " ", match.group(1)).strip()[:80]}"'

        for line in source_code.splitlines()[:10]:
            stripped = line.strip()
            if stripped.startswith('//'):
                text = stripped.lstrip('/').strip()
                if len(text) > 5 and not text.startswith('eslint'):
                    return text[:100]
            elif stripped.startswith('#') and not stripped.startswith('#!'):
                text = stripped.lstrip('#').strip()
                if len(text) > 5:
                    return text[:100]
    except Exception:
        pass
    return ""


def parse_python_file(file_path, source_code):
    tree = ast.parse(source_code)
    imports, functions, classes, calls = [], [], [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
    return imports, functions, classes, calls


def parse_js_ts_file(source_code):
    imports = re.findall(r"import\s+.*?\s+from\s+['\"]([^'\"]+)['\"]", source_code)
    imports += re.findall(r"require\(['\"]([^'\"]+)['\"]\)", source_code)

    functions = re.findall(r"function\s+([a-zA-Z0-9_]+)", source_code)
    functions += re.findall(r"(?:export\s+)?const\s+([a-zA-Z0-9_]+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>", source_code)

    classes = re.findall(r"class\s+([a-zA-Z0-9_]+)", source_code)
    return imports, functions, classes, []


def parse_repository(repo_path):
    all_data = []

    valid_extensions = ('.py', '.js', '.jsx', '.ts', '.tsx', '.html', '.css', '.json', '.md', '.java', '.cpp', '.c', '.go')
    ignored_dirs = {'.git', 'node_modules', '__pycache__', 'venv', '.venv', 'dist', 'build', 'target'}

    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in ignored_dirs]

        for file in filenames:
            if file == "contexa_generated_readme.md":
                continue
            if not file.endswith(valid_extensions):
                continue

            file_path = os.path.join(root, file)
            imports, functions, classes, calls = [], [], [], []

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    source_code = f.read()

                if file.endswith('.py'):
                    imports, functions, classes, calls = parse_python_file(file_path, source_code)
                elif file.endswith(('.js', '.jsx', '.ts', '.tsx')):
                    imports, functions, classes, calls = parse_js_ts_file(source_code)
                elif file.endswith('.html'):
                    imports = re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', source_code)
                    imports += re.findall(r'<link[^>]+href=["\']([^"\']+\.css[^"\']*)["\']', source_code)
                elif file.endswith(('.java', '.kt')):
                    imports = re.findall(r"import\s+([a-zA-Z0-9_.]+)", source_code)
                    classes = re.findall(r"class\s+([a-zA-Z0-9_]+)", source_code)
                elif file.endswith(('.cpp', '.c', '.h', '.hpp')):
                    imports = re.findall(r"#include\s+[<\"]([^>\"]+)[>\"]", source_code)
                    classes = re.findall(r"class\s+([a-zA-Z0-9_]+)", source_code)

                summary = _extract_summary(file_path, source_code)

                all_data.append({
                    "file": file_path.replace("\\", "/"),
                    "imports": imports,
                    "functions": list(dict.fromkeys(functions)),
                    "classes": list(dict.fromkeys(classes)),
                    "calls": calls,
                    "summary": summary,
                })
            except Exception:
                pass

    return all_data
