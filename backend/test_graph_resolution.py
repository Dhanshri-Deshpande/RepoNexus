import os
import tempfile

from app import _serialize_graph_data
from graph_builder import build_dependency_graph
from impact_analysis import impact_analysis
from parser import parse_repository


def _write(base, rel, content):
    full = os.path.join(base, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    return full.replace("\\", "/")


def test_monorepo_relative_imports_do_not_collide():
    with tempfile.TemporaryDirectory() as tmp:
        billing_utils = _write(tmp, "billing/utils.ts", "export const tax = () => 1;\n")
        billing_index = _write(
            tmp,
            "billing/index.ts",
            "import { tax } from './utils';\nexport const bill = () => tax();\n",
        )
        billing_nested = _write(
            tmp,
            "billing/nested/calc.ts",
            "import { tax } from '../utils';\nexport const calc = () => tax();\n",
        )
        auth_utils = _write(tmp, "auth/utils.ts", "export const verify = () => true;\n")
        auth_index = _write(
            tmp,
            "auth/index.ts",
            "import { verify } from './utils';\nexport const check = () => verify();\n",
        )

        parsed = parse_repository(tmp)
        graph = build_dependency_graph(parsed)

        assert graph.has_edge(billing_index, billing_utils)
        assert not graph.has_edge(billing_index, auth_utils)

        assert graph.has_edge(billing_nested, billing_utils)
        assert not graph.has_edge(billing_nested, auth_utils)

        assert graph.has_edge(auth_index, auth_utils)
        assert not graph.has_edge(auth_index, billing_utils)

        # Blast radius must remain isolated per package
        assert set(impact_analysis(graph, billing_utils)) == {billing_index, billing_nested}
        assert set(impact_analysis(graph, auth_utils)) == {auth_index}

        # Exact import statement and line number tracked on each edge
        edge_meta = graph[billing_index][billing_utils]["imports"]
        assert len(edge_meta) == 1
        assert edge_meta[0]["line"] == 1
        assert edge_meta[0]["statement"] == "import { tax } from './utils';"

        # Node labels disambiguated when basenames collide
        serialized = _serialize_graph_data(graph)
        labels_by_title = {n["title"]: n["label"] for n in serialized["nodes"]}
        assert labels_by_title[billing_utils] == "billing/utils.ts"
        assert labels_by_title[auth_utils] == "auth/utils.ts"

        matching_edges = [
            e for e in serialized["edges"]
            if e["source_file"] == billing_index and e["target_file"] == billing_utils
        ]
        assert len(matching_edges) == 1
        assert matching_edges[0]["imports"][0]["statement"] == "import { tax } from './utils';"


def test_python_relative_and_multi_import_edge_metadata():
    with tempfile.TemporaryDirectory() as tmp:
        _write(tmp, "services/billing/__init__.py", "")
        _write(tmp, "services/auth/__init__.py", "")
        b_utils = _write(tmp, "services/billing/utils.py", "def charge():\n    return 1\n")
        a_utils = _write(tmp, "services/auth/utils.py", "def verify():\n    return True\n")
        b_handler = _write(
            tmp,
            "services/billing/handler.py",
            "from . import utils\nfrom .utils import charge\n",
        )
        b_worker = _write(
            tmp,
            "services/billing/sub/worker.py",
            "from ..utils import charge\n",
        )
        a_handler = _write(
            tmp,
            "services/auth/handler.py",
            "from .utils import verify\n",
        )

        parsed = parse_repository(tmp)
        graph = build_dependency_graph(parsed)

        assert graph.has_edge(b_handler, b_utils)
        assert not graph.has_edge(b_handler, a_utils)
        assert graph.has_edge(b_worker, b_utils)
        assert graph.has_edge(a_handler, a_utils)
        assert not graph.has_edge(a_handler, b_utils)

        # Both import lines between b_handler and b_utils should be preserved in edge metadata
        statements = [imp["statement"] for imp in graph[b_handler][b_utils]["imports"]]
        assert "from . import utils" in statements
        assert "from .utils import charge" in statements
