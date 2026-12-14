import json
from parser import parse_repository
from graph_builder import build_dependency_graph
from impact_analysis import impact_analysis
import os

def test_impact():
    # Resolve the path dynamically based on where this script is located
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_path = os.path.join(script_dir, "repos", "1")
    
    if not os.path.exists(repo_path):
        print(f"Error: {repo_path} does not exist. Make sure you have a cloned repo.")
        return


    print("1. Parsing repository files...")
    parsed_files = parse_repository(repo_path)
    print(f"Parsed {len(parsed_files)} Python files.")

    print("2. Building dependency graph...")
    graph = build_dependency_graph(parsed_files)
    print(f"Graph created with {len(graph.nodes())} nodes and {len(graph.edges())} edges.")

    # Let's search for a file in the repo to target (e.g. auth.py from a flask app)
    target_node = None
    target_search = "auth.py"
    
    for node in graph.nodes():
        if target_search in node:
            target_node = node
            break

    if not target_node:
        print(f"Could not find any file matching '{target_search}' in the graph.")
        return

    print(f"\n3. Target File Selected: {target_node}")
    
    print("4. Calculating Impact (files that depend on target)...")
    affected_files = impact_analysis(graph, target_node)
    
    print("\n--- IMPACT REPORT ---")
    print(f"Target: {target_node}")
    print(f"Affected Files ({len(affected_files)}):")
    for file in affected_files:
        print(f"  - {file}")
        
    risk_level = "HIGH" if len(affected_files) > 5 else ("MEDIUM" if len(affected_files) > 2 else "LOW")
    print(f"Risk Level: {risk_level}")

if __name__ == "__main__":
    test_impact()
