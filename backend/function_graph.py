import networkx as nx


def build_function_graph(
    parsed_files
):

    graph = nx.DiGraph()

    for file_data in parsed_files:

        functions = file_data["functions"]
        calls = file_data["calls"]

        for function in functions:

            graph.add_node(function)

            for call in calls:

                graph.add_edge(
                    function,
                    call
                )

    return graph