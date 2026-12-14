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


def _extract_snippet(lines, start_line, end_line=None):
    """Extract a clean single-line source snippet for a 1-indexed line span."""
    if not lines or start_line < 1:
        return ""
    end = end_line if end_line and end_line >= start_line else start_line
    snippet_lines = [line.strip() for line in lines[start_line - 1 : end] if line.strip()]
    return re.sub(r"\s+", " ", " ".join(snippet_lines)).strip()


def _add_import_record(imports, import_records, module_spec, statement, line, symbols=None):
    if not module_spec:
        return
    imports.append(module_spec)
    record = {
        "module": module_spec,
        "statement": statement or module_spec,
        "line": line,
    }
    if symbols:
        record["symbols"] = symbols
    import_records.append(record)


def parse_python_file(file_path, source_code):
    tree = ast.parse(source_code)
    lines = source_code.splitlines()
    imports, import_records, functions, classes, calls = [], [], [], [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            stmt = _extract_snippet(lines, node.lineno, getattr(node, "end_lineno", None))
            for alias in node.names:
                _add_import_record(imports, import_records, alias.name, stmt, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            stmt = _extract_snippet(lines, node.lineno, getattr(node, "end_lineno", None))
            dots = "." * (getattr(node, "level", 0) or 0)
            symbols = [alias.name for alias in node.names if alias.name != "*"]
            if node.module:
                spec = f"{dots}{node.module}"
                _add_import_record(imports, import_records, spec, stmt, node.lineno, symbols=symbols)
            elif dots:
                # e.g. `from . import utils`
                for alias in node.names:
                    if alias.name != "*":
                        _add_import_record(imports, import_records, f"{dots}{alias.name}", stmt, node.lineno)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
    return imports, functions, classes, calls, import_records


def parse_js_ts_file(source_code):
    imports, import_records = [], []
    seen_spans = set()

    patterns = (
        re.compile(r"(?:^|\n)[ \t]*(import\s+(?:[^;'\"]*?\s+from\s+)['\"]([^'\"]+)['\"][ \t]*;?)", re.MULTILINE),
        re.compile(r"(?:^|\n)[ \t]*(export\s+(?:[^;'\"]*?\s+from\s+)['\"]([^'\"]+)['\"][ \t]*;?)", re.MULTILINE),
        re.compile(r"(?:^|\n)[ \t]*(import\s+['\"]([^'\"]+)['\"][ \t]*;?)", re.MULTILINE),
        re.compile(r"([^\n;]*?\brequire\(\s*['\"]([^'\"]+)['\"]\s*\)[^\n;]*;?)", re.MULTILINE),
        re.compile(r"([^\n;]*?\bimport\(\s*['\"]([^'\"]+)['\"]\s*\)[^\n;]*;?)", re.MULTILINE),
    )

    for pattern in patterns:
        for match in pattern.finditer(source_code):
            stmt = re.sub(r"\s+", " ", match.group(1)).strip()
            module_spec = match.group(2).strip()
            line = source_code[: match.start(1)].count("\n") + 1
            key = (line, module_spec)
            if key in seen_spans:
                continue
            seen_spans.add(key)
            _add_import_record(imports, import_records, module_spec, stmt, line)

    import_records.sort(key=lambda r: r["line"])

    functions = re.findall(r"function\s+([a-zA-Z0-9_]+)", source_code)
    functions += re.findall(r"(?:export\s+)?const\s+([a-zA-Z0-9_]+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>", source_code)

    classes = re.findall(r"class\s+([a-zA-Z0-9_]+)", source_code)
    return imports, functions, classes, [], import_records


def _parse_regex_imports(source_code, pattern):
    imports, import_records = [], []
    for match in re.finditer(pattern, source_code, re.IGNORECASE):
        module_spec = match.group(1).strip()
        line = source_code[: match.start()].count("\n") + 1
        stmt = re.sub(r"\s+", " ", match.group(0)).strip()
        _add_import_record(imports, import_records, module_spec, stmt, line)
    return imports, import_records


def parse_repository(repo_path):
    all_data = []

    valid_extensions = ('.py', '.js', '.jsx', '.ts', '.tsx', '.html', '.css', '.json', '.md', '.java', '.kt', '.cpp', '.c', '.h', '.hpp', '.go')
    ignored_dirs = {'.git', 'node_modules', '__pycache__', 'venv', '.venv', 'dist', 'build', 'target'}

    for root, dirs, filenames in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in ignored_dirs]

        for file in filenames:
            if file == "contexa_generated_readme.md":
                continue
            if not file.endswith(valid_extensions):
                continue

            file_path = os.path.join(root, file)
            imports, functions, classes, calls, import_records = [], [], [], [], []

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    source_code = f.read()

                if file.endswith('.py'):
                    imports, functions, classes, calls, import_records = parse_python_file(file_path, source_code)
                elif file.endswith(('.js', '.jsx', '.ts', '.tsx')):
                    imports, functions, classes, calls, import_records = parse_js_ts_file(source_code)
                elif file.endswith('.html'):
                    s_imports, s_records = _parse_regex_imports(source_code, r'<script[^>]+src=["\']([^"\']+)["\'][^>]*>(?:</script>)?')
                    l_imports, l_records = _parse_regex_imports(source_code, r'<link[^>]+href=["\']([^"\']+\.css[^"\']*)["\'][^>]*>')
                    imports = s_imports + l_imports
                    import_records = sorted(s_records + l_records, key=lambda r: r["line"])
                elif file.endswith(('.java', '.kt')):
                    imports, import_records = _parse_regex_imports(source_code, r"import\s+([a-zA-Z0-9_.]+)\s*;?")
                    classes = re.findall(r"class\s+([a-zA-Z0-9_]+)", source_code)
                elif file.endswith(('.cpp', '.c', '.h', '.hpp')):
                    imports, import_records = _parse_regex_imports(source_code, r"#include\s+[<\"]([^>\"]+)[>\"]")
                    classes = re.findall(r"class\s+([a-zA-Z0-9_]+)", source_code)

                summary = _extract_summary(file_path, source_code)

                all_data.append({
                    "file": file_path.replace("\\", "/"),
                    "imports": imports,
                    "import_records": import_records,
                    "functions": list(dict.fromkeys(functions)),
                    "classes": list(dict.fromkeys(classes)),
                    "calls": calls,
                    "summary": summary,
                })
            except Exception:
                pass

    return all_data
