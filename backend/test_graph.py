from parser import parse_repository
from graph_builder import build_dependency_graph

all_data = parse_repository(
    "repos/1"
)

graph = build_dependency_graph(
    all_data
)

print(
    "Nodes:",
    graph.number_of_nodes()
)

print(
    "Edges:",
    graph.number_of_edges()
)

for edge in list(graph.edges())[:20]:
    print(edge)