import networkx as nx

def function_impact(graph, function_name):

    if function_name not in graph:
        return []

    return list(
        nx.ancestors(
            graph,
            function_name
        )
    )