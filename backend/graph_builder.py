import posixpath
from collections import defaultdict

import networkx as nx

_CODE_EXTENSIONS = ('.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.kt', '.c', '.cpp', '.h', '.hpp', '.go')
_ASSET_EXTENSIONS = ('.css', '.scss', '.sass', '.less', '.html', '.htm', '.json')
_ALL_EXTENSIONS = _CODE_EXTENSIONS + _ASSET_EXTENSIONS


def _norm_path(path):
    return posixpath.normpath(path.replace("\\", "/"))


def _common_dir_depth(path_a, path_b):
    parts_a = [p for p in posixpath.dirname(path_a).split("/") if p and p != "."]
    parts_b = [p for p in posixpath.dirname(path_b).split("/") if p and p != "."]
    depth = 0
    for a, b in zip(parts_a, parts_b):
        if a != b:
            break
        depth += 1
    return depth


def _resolve_candidate_path(candidate, all_files):
    """Resolve an exact normalized candidate path with extensions or index/__init__ files."""
    if not candidate or candidate == ".":
        return None
    cand = _norm_path(candidate)
    if cand in all_files:
        return cand
    for ext in _ALL_EXTENSIONS:
        with_ext = f"{cand}{ext}"
        if with_ext in all_files:
            return with_ext
    for ext in _ALL_EXTENSIONS:
        idx_file = f"{cand}/index{ext}"
        if idx_file in all_files:
            return idx_file
    init_file = f"{cand}/__init__.py"
    if init_file in all_files:
        return init_file
    return None


def _suffix_candidates(path_spec):
    spec = path_spec.strip("/")
    if not spec:
        return []
    cands = [spec]
    for ext in _ALL_EXTENSIONS:
        cands.append(f"{spec}{ext}")
    for ext in _ALL_EXTENSIONS:
        cands.append(f"{spec}/index{ext}")
    cands.append(f"{spec}/__init__.py")
    return cands


def _resolve_suffix_match(path_spec, source_file, all_files):
    """Match a relative/dotted suffix against path boundaries, preferring nearest ancestor."""
    cands = _suffix_candidates(path_spec)
    matches = []
    for cand in cands:
        suffix = f"/{cand}"
        for f in all_files:
            if f == cand or f.endswith(suffix):
                matches.append(f)
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    # Disambiguate by longest shared directory prefix with source_file
    matches = list(dict.fromkeys(matches))
    matches.sort(key=lambda m: (-_common_dir_depth(source_file, m), len(m), m))
    top_depth = _common_dir_depth(source_file, matches[0])
    second_depth = _common_dir_depth(source_file, matches[1])
    if top_depth > second_depth:
        return matches[0]
    # Prefer the shortest exact path if depths tie equally
    return matches[0]


def _resolve_import_targets(source_file, module_spec, all_files, basename_index, symbols=None):
    """Resolve an import spec from source_file to zero or more target file paths."""
    spec = module_spec.split("?")[0].split("#")[0].strip().replace("\\", "/")
    if not spec:
        return []

    source_dir = posixpath.dirname(source_file)
    if source_dir == ".":
        source_dir = ""

    # 1. Explicit filesystem relative import (./utils, ../shared/utils, ./styles.css)
    if spec.startswith("./") or spec.startswith("../") or spec in (".", ".."):
        joined = posixpath.join(source_dir, spec) if source_dir else spec
        resolved = _resolve_candidate_path(joined, all_files)
        return [resolved] if resolved else []

    # 2. Explicit Python relative import (.utils, ..shared.db, .)
    if spec.startswith("."):
        level = len(spec) - len(spec.lstrip("."))
        rest = spec[level:]
        base_dir = source_dir
        for _ in range(level - 1):
            if not base_dir:
                break
            base_dir = posixpath.dirname(base_dir)
            if base_dir == ".":
                base_dir = ""

        targets = []
        if rest:
            rel_path = rest.replace(".", "/")
            joined = f"{base_dir}/{rel_path}" if base_dir else rel_path
            if symbols:
                for sym in symbols:
                    sym_hit = _resolve_candidate_path(f"{joined}/{sym}", all_files)
                    if sym_hit:
                        targets.append(sym_hit)
            direct_hit = _resolve_candidate_path(joined, all_files)
            if direct_hit and (not targets or not direct_hit.endswith("/__init__.py")):
                targets.append(direct_hit)
        return list(dict.fromkeys(targets))

    # 3. Non-relative path or dotted module import
    norm_spec = spec[2:] if spec.startswith(("@/", "~/")) else spec
    has_slash = "/" in norm_spec
    is_asset = norm_spec.endswith(_ASSET_EXTENSIONS)

    if has_slash or is_asset:
        # Check relative to source directory first (e.g. HTML <script src="js/app.js"> or C #include "sub/foo.h")
        local_joined = posixpath.join(source_dir, norm_spec) if source_dir else norm_spec
        local_hit = _resolve_candidate_path(local_joined, all_files)
        if local_hit:
            return [local_hit]

        suffix_hit = _resolve_suffix_match(norm_spec, source_file, all_files)
        return [suffix_hit] if suffix_hit else []

    # 4. Dotted module path (e.g. billing.utils, ai.agent) or bare module name (e.g. utils, database)
    if "." in norm_spec:
        # Check exact asset/file filename in same directory first (e.g. "style.css" or "utils.py")
        local_hit = _resolve_candidate_path(posixpath.join(source_dir, norm_spec) if source_dir else norm_spec, all_files)
        if local_hit:
            return [local_hit]

        dotted_path = norm_spec.replace(".", "/")
        targets = []
        if symbols:
            for sym in symbols:
                sym_hit = _resolve_suffix_match(f"{dotted_path}/{sym}", source_file, all_files)
                if sym_hit:
                    targets.append(sym_hit)

        suffix_hit = _resolve_suffix_match(dotted_path, source_file, all_files)
        if suffix_hit and (not targets or not suffix_hit.endswith("/__init__.py")):
            targets.append(suffix_hit)
        if targets:
            return list(dict.fromkeys(targets))

        # Final dotted segment fallback only if unambiguous
        tail = norm_spec.split(".")[-1]
        tail_candidates = basename_index.get(tail, [])
        if len(tail_candidates) == 1:
            return [tail_candidates[0]]
        return []

    # Bare single-segment name (e.g. `import database`, `from billing import utils`)
    targets = []
    if symbols:
        for sym in symbols:
            sym_hit = _resolve_suffix_match(f"{norm_spec}/{sym}", source_file, all_files)
            if sym_hit:
                targets.append(sym_hit)
        if targets:
            return list(dict.fromkeys(targets))

    same_dir_hit = _resolve_candidate_path(posixpath.join(source_dir, norm_spec) if source_dir else norm_spec, all_files)
    if same_dir_hit:
        return [same_dir_hit]

    candidates = basename_index.get(norm_spec, [])
    if len(candidates) == 1:
        return [candidates[0]]

    # If multiple files share the basename (e.g. billing/utils.ts & auth/utils.ts),
    # do not arbitrarily pick one unless there is a direct sibling/same-package match.
    same_dir_matches = [c for c in candidates if posixpath.dirname(c) == source_dir]
    if len(same_dir_matches) == 1:
        return [same_dir_matches[0]]

    return []


def build_dependency_graph(parsed_files):
    """Build a directed file dependency graph with import statement metadata on each edge."""
    graph = nx.DiGraph()
    all_files = set()
    basename_index = defaultdict(list)

    normalized_entries = []
    for file_data in parsed_files:
        norm_file = _norm_path(file_data["file"])
        all_files.add(norm_file)
        filename = posixpath.basename(norm_file)
        basename_index[filename].append(norm_file)
        for ext in _CODE_EXTENSIONS:
            if filename.endswith(ext):
                basename_index[filename[:-len(ext)]].append(norm_file)
                break
        normalized_entries.append((norm_file, file_data))

    for source_file, file_data in normalized_entries:
        graph.add_node(source_file)

        records = file_data.get("import_records")
        if records is None:
            records = [{"module": imp, "statement": imp, "line": None} for imp in file_data.get("imports", [])]

        for rec in records:
            module_spec = rec.get("module", "")
            targets = _resolve_import_targets(
                source_file,
                module_spec,
                all_files,
                basename_index,
                symbols=rec.get("symbols"),
            )
            for target_file in targets:
                if not target_file or target_file == source_file:
                    continue
                import_detail = {
                    "module": module_spec,
                    "statement": rec.get("statement") or module_spec,
                    "line": rec.get("line"),
                }
                if graph.has_edge(source_file, target_file):
                    existing_imports = graph[source_file][target_file].setdefault("imports", [])
                    if import_detail not in existing_imports:
                        existing_imports.append(import_detail)
                else:
                    graph.add_edge(source_file, target_file, imports=[import_detail])

    return graph
