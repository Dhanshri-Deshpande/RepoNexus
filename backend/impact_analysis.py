import networkx as nx


def impact_analysis(
    graph,
    target_file
):

    if target_file not in graph:

        return []

    return list(
        nx.ancestors(
            graph,
            target_file
        )
    )