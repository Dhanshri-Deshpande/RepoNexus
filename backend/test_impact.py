from parser import parse_repository
from graph_builder import build_dependency_graph
from impact_analysis import impact_analysis

all_data = parse_repository(
    "repos/1"
)

graph = build_dependency_graph(
    all_data
)

target = None

for node in graph.nodes():

    if node.endswith("auth.py"):

        target = node

        break

print("Target File:")
print(target)

affected = impact_analysis(
    graph,
    target
)

print("\nAffected Files:")

for file in affected:

    print(file)