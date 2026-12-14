from parser import parse_repository
from function_graph import build_function_graph

all_data = parse_repository("repos/1")

graph = build_function_graph(all_data)

print("Nodes:", graph.number_of_nodes())
print("Edges:", graph.number_of_edges())

for edge in list(graph.edges())[:20]:
    print(edge)