import os
import networkx as nx


_CODE_EXTENSIONS = ('.py', '.js', '.jsx', '.ts', '.tsx')
_ASSET_EXTENSIONS = ('.css', '.scss', '.sass', '.less', '.html', '.htm', '.json')


def build_dependency_graph(parsed_files):
    """Build a directed file dependency graph from parsed repository metadata."""
    graph = nx.DiGraph()
    module_map = {}

    for file_data in parsed_files:
        file_path = file_data["file"]
        filename = os.path.basename(file_path)

        # Map exact filename (e.g. style.css, index.html) and extensionless code module name
        module_map[filename] = file_path
        for ext in _CODE_EXTENSIONS:
            if filename.endswith(ext):
                module_map[filename[:-len(ext)]] = file_path
                break

    for file_data in parsed_files:
        source_file = file_data["file"]
        graph.add_node(source_file)

        for imported_module in file_data["imports"]:
            # Strip URL query/hash and take the trailing segment
            raw_name = imported_module.split('?')[0].split('#')[0].split('/')[-1].strip()
            if not raw_name:
                continue

            target_file = module_map.get(raw_name)

            if not target_file:
                clean_import = raw_name
                for ext in _CODE_EXTENSIONS:
                    if clean_import.endswith(ext):
                        clean_import = clean_import[:-len(ext)]
                        break

                target_file = module_map.get(clean_import)

                # For Python dotted imports (e.g., package.submodule), check final segment
                if not target_file and not raw_name.endswith(_ASSET_EXTENSIONS):
                    target_file = module_map.get(clean_import.split('.')[-1])

            if target_file and target_file != source_file:
                graph.add_edge(source_file, target_file)

    return graph
