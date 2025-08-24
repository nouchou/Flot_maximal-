# max_flow/algorithms.py

from collections import defaultdict, deque

def manuel_bloch_complete_flow(graph, source, sink, trace_steps=False):
    """
    Algorithme de Manuel Bloch respectant la règle :
    - À chaque itération, choisir l’arc praticable de capacité résiduelle strictement positive la plus faible.
    - Déterminer un chemin simple passant par cet arc.
    - Si le chemin est élémentaire, faire passer le flux sur tout le chemin.
    - Si le chemin n’est pas élémentaire (circuit), bloquer l’arc de capacité la plus faible du circuit.
    """
    from copy import deepcopy

    flow = defaultdict(lambda: defaultdict(int))
    steps = [] if trace_steps else None

    # Fonction pour obtenir la capacité résiduelle d'un arc
    def residual_capacity(u, v):
        return graph[u][v] - flow[u][v]

    # Fonction pour trouver tous les arcs praticables (résiduelle > 0)
    def get_praticable_arcs():
        arcs = []
        for u in graph:
            for v in graph[u]:
                res = residual_capacity(u, v)
                if res > 0:
                    arcs.append((u, v, res))
        return arcs

    # Fonction pour trouver un chemin simple passant par (i0, j0)
    def find_simple_path_through_arc(i0, j0):
        # BFS depuis la source jusqu'à i0
        from_source = {}
        queue = deque([source])
        visited = {source}
        while queue:
            node = queue.popleft()
            if node == i0:
                break
            for neighbor in graph[node]:
                if residual_capacity(node, neighbor) > 0 and neighbor not in visited:
                    from_source[neighbor] = node
                    visited.add(neighbor)
                    queue.append(neighbor)
        if i0 not in visited:
            return None  # Pas de chemin source->i0

        # BFS depuis j0 jusqu'au puits
        to_sink = {}
        queue = deque([j0])
        visited2 = {j0}
        while queue:
            node = queue.popleft()
            if node == sink:
                break
            for neighbor in graph[node]:
                if residual_capacity(node, neighbor) > 0 and neighbor not in visited2:
                    to_sink[neighbor] = node
                    visited2.add(neighbor)
                    queue.append(neighbor)
        if sink not in visited2:
            return None  # Pas de chemin j0->sink

        # Reconstituer le chemin source->i0
        path = []
        cur = i0
        while cur != source:
            prev = from_source[cur]
            path.append((prev, cur))
            cur = prev
        path.reverse()
        # Ajouter (i0, j0)
        path.append((i0, j0))
        # Reconstituer le chemin j0->sink
        cur = j0
        while cur != sink:
            nxt = None
            for k, v in to_sink.items():
                if v == cur:
                    nxt = k
                    break
            if nxt is None:
                # Parcours normal
                nxt = [k for k, v in to_sink.items() if v == cur]
                if nxt:
                    nxt = nxt[0]
                else:
                    break
            path.append((cur, nxt))
            cur = nxt
        # Vérifier si le chemin est élémentaire (pas de cycle)
        nodes_in_path = []
        for u, v in path:
            nodes_in_path.append(u)
        nodes_in_path.append(path[-1][1])
        if len(set(nodes_in_path)) == len(nodes_in_path):
            return path  # Élémentaire
        else:
            return path  # Non élémentaire, mais on détectera le cycle plus bas

    # Fonction pour détecter un cycle dans un chemin
    def find_cycle_in_path(path):
        node_pos = {}
        for idx, (u, v) in enumerate(path):
            if u in node_pos:
                # Cycle trouvé
                start = node_pos[u]
                return path[start:idx+1]
            node_pos[u] = idx
        return None

    # Calculer la somme des capacités entrantes au puits
    incoming_capacity = sum(graph[u][sink] for u in graph if sink in graph[u])

    while True:
        praticable_arcs = get_praticable_arcs()
        if not praticable_arcs:
            break
        # Choisir l'arc de capacité résiduelle strictement positive la plus faible
        i0, j0, min_res = min(praticable_arcs, key=lambda x: x[2])
        # Trouver un chemin simple passant par (i0, j0)
        path = find_simple_path_through_arc(i0, j0)
        if not path:
            # Impossible de trouver un chemin, bloqué
            break
        # Vérifier si le chemin est élémentaire
        nodes_in_path = []
        for u, v in path:
            nodes_in_path.append(u)
        nodes_in_path.append(path[-1][1])
        is_elementary = len(set(nodes_in_path)) == len(nodes_in_path)
        if is_elementary:
            # Faire passer le flux min_res sur tout le chemin
            for u, v in path:
                flow[u][v] += min_res
                flow[v][u] -= min_res
            incoming_capacity -= min_res
            if trace_steps:
                current_flow = {}
                for u in flow:
                    current_flow[u] = dict(flow[u])
                total_flow = sum(flow[u][sink] for u in flow if sink in flow[u])
                steps.append({
                    'type': 'bloch_step',
                    'algo': 'manuel_bloch',
                    'flow_value': total_flow,
                    'flow': deepcopy(current_flow),
                    'augmenting_path': deepcopy(path),
                    'path_flow': min_res,
                    'remaining_capacity': incoming_capacity,
                    'elementary': True
                })
        else:
            # Il y a un cycle, bloquer l’arc de capacité la plus faible du circuit
            cycle = find_cycle_in_path(path)
            if not cycle:
                break  # Sécurité
            min_arc = min(cycle, key=lambda arc: residual_capacity(arc[0], arc[1]))
            # On bloque cet arc (on met sa capacité à la valeur du flot actuel)
            u, v = min_arc
            flow[u][v] += residual_capacity(u, v)
            flow[v][u] -= residual_capacity(u, v)
            if trace_steps:
                current_flow = {}
                for u2 in flow:
                    current_flow[u2] = dict(flow[u2])
                total_flow = sum(flow[u][sink] for u in flow if sink in flow[u])
                steps.append({
                    'type': 'bloch_step',
                    'algo': 'manuel_bloch',
                    'flow_value': total_flow,
                    'flow': deepcopy(current_flow),
                    'augmenting_path': deepcopy(path),
                    'path_flow': 0,
                    'blocked_arc': min_arc,
                    'elementary': False
                })
        # Arrêt si plus de capacité entrante au puits
        if incoming_capacity <= 0:
            break

    complete_flow_value = sum(flow[u][sink] for u in flow if sink in flow[u])
    if trace_steps:
        return complete_flow_value, flow, steps
    return complete_flow_value, flow

def flot_max_from_complete(graph, source, sink, complete_flow=None, trace_steps=False):
    """
    Implémentation modifiée de Ford-Fulkerson pour obtenir un flot maximal à partir d'un flot complet.
    
    Args:
        graph: dictionnaire représentant le graphe orienté avec capacités
        source: nœud source
        sink: nœud puits
        complete_flow: flot complet initial (si None, utilise l'algorithme de Manuel Bloch)
        trace_steps: si True, renvoie les étapes intermédiaires du calcul
        
    Returns:
        (flot_max, flot, steps) où:
            flot_max est la valeur du flot maximal
            flot est un dictionnaire de dictionnaires représentant le flot sur chaque arc
            steps est une liste d'étapes intermédiaires si trace_steps=True
    """
    # Si aucun flot complet n'est fourni, utiliser l'algorithme de Manuel Bloch
    if complete_flow is None:
        _, flow, initial_steps = manuel_bloch_complete_flow(graph, source, sink, trace_steps)
    else:
        flow = complete_flow
        initial_steps = []
    
    steps = initial_steps if trace_steps else None
    iteration = len(initial_steps) if initial_steps else 0

    # Fonction BFS pour trouver un chemin augmentant et marquer les sommets
    def bfs(graph, source, sink, parent):
        visited = set()
        queue = deque([source])
        visited.add(source)
        marking = [source]
        while queue:
            u = queue.popleft()
            for v in graph[u]:
                residual_capacity = graph[u][v] - flow[u][v]
                if v not in visited and residual_capacity > 0:
                    queue.append(v)
                    visited.add(v)
                    parent[v] = u
                    marking.append(v)
        return sink in visited, marking

    max_flow = sum(flow[u][sink] for u in flow if sink in flow[u])
    parent = {}

    while True:
        found, marking = bfs(graph, source, sink, parent)
        if not found:
            break
        iteration += 1
        path_flow = float("Inf")
        s = sink
        augmenting_path = []
        current = sink
        while current != source:
            augmenting_path.append((parent[current], current))
            current = parent[current]
        augmenting_path.reverse()
        s = sink
        while s != source:
            path_flow = min(path_flow, graph[parent[s]][s] - flow[parent[s]][s])
            s = parent[s]
        max_flow += path_flow
        v = sink
        while v != source:
            u = parent[v]
            flow[u][v] += path_flow
            flow[v][u] -= path_flow
            v = parent[v]
        if trace_steps:
            # Calcul du graphe résiduel à cette étape
            residual_graph = {}
            for u in graph:
                residual_graph[u] = {}
                for v in graph[u]:
                    residual_graph[u][v] = graph[u][v] - flow[u][v]
            current_flow = {}
            for u in flow:
                current_flow[u] = dict(flow[u])
            steps.append({
                'type': 'ff_step',
                'iteration': iteration,
                'flow_value': max_flow,
                'flow': current_flow,
                'augmenting_path': augmenting_path,
                'path_flow': path_flow,
                'saturated_edges': [
                    (u, v) for u in graph for v in graph[u] 
                    if flow[u][v] == graph[u][v] and flow[u][v] > 0
                ],
                'residual_graph': residual_graph,
                'marking': marking
            })
    if trace_steps:
        return max_flow, flow, steps
    return max_flow, flow

def ford_fulkerson(graph, source, sink, trace_steps=False):
    """Version optimisée avec gestion en temps réel"""
    if not graph or source not in graph or sink not in graph:
        raise ValueError("Source ou puits invalide")
        
    flow = defaultdict(lambda: defaultdict(int))
    steps = [] if trace_steps else None

    def find_path(graph, source, sink, parent):
        visited = {source}
        queue = deque([source])
        parent.clear()
        marking = [source]
        while queue:
            u = queue.popleft()
            for v in graph[u]:
                residual = graph[u][v] - flow[u][v]
                if v not in visited and residual > 0:
                    visited.add(v)
                    queue.append(v)
                    parent[v] = u
                    marking.append(v)
                    if v == sink:
                        return True, marking
        return False, marking

    max_flow = 0
    parent = {}
    iteration = 0

    while True:
        found, marking = find_path(graph, source, sink, parent)
        if not found:
            break
        path_flow = float('inf')
        s = sink
        augmenting_path = []
        while s != source:
            p = parent[s]
            augmenting_path.append((p, s))
            path_flow = min(path_flow, graph[p][s] - flow[p][s])
            s = p
        augmenting_path.reverse()
        max_flow += path_flow
        v = sink
        while v != source:
            u = parent[v]
            flow[u][v] += path_flow
            flow[v][u] -= path_flow
            v = parent[v]
        if trace_steps:
            iteration += 1
            # Calcul du graphe résiduel à cette étape
            residual_graph = {}
            for u in graph:
                residual_graph[u] = {}
                for v in graph[u]:
                    residual_graph[u][v] = graph[u][v] - flow[u][v]
            current_flow = {}
            for u in flow:
                current_flow[u] = dict(flow[u])
            steps.append({
                'type': 'ff_step',
                'iteration': iteration,
                'flow_value': max_flow,
                'flow': current_flow,
                'augmenting_path': augmenting_path,
                'path_flow': path_flow,
                'saturated_edges': [(u, v) for u in graph for v in graph[u] 
                                  if flow[u][v] == graph[u][v] and flow[u][v] > 0],
                'residual_graph': residual_graph,
                'marking': marking
            })

    return (max_flow, flow, steps) if trace_steps else (max_flow, flow)

def convert_edges_to_graph(edges):
    """
    Convertit une liste d'arêtes en graphe (dictionnaire de dictionnaires)
    
    Args:
        edges: liste de tuples (u, v, capacity)
        
    Returns:
        dictionnaire représentant le graphe
    """
    graph = defaultdict(dict)
    
    for u, v, capacity in edges:
        graph[u][v] = capacity
        # Initialiser le flot inverse à 0 si nécessaire
        if v not in graph:
            graph[v] = {}
    
    return graph

def manuel_bloch_plus_ford_fulkerson(graph, source, sink, trace_steps=False):
    """
    Calcule un flot maximal en deux étapes :
    1. Recherche d’un flot complet par l’algorithme de MANUEL BLOCH
    2. Obtention d’un flot maximal à partir de ce flot complet par FORD-FULKERSON

    Retourne : (max_flow, flow, steps)
    """
    # 1. Flot complet par Manuel Bloch
    complete_flow_value, flow, steps_bloch = manuel_bloch_complete_flow(graph, source, sink, trace_steps=True)
    # 2. Flot maximal à partir du flot complet par Ford-Fulkerson
    max_flow, flow, steps_ff = flot_max_from_complete(graph, source, sink, complete_flow=flow, trace_steps=True)
    # Fusionner les étapes
    steps = steps_bloch + steps_ff
    if trace_steps:
        return max_flow, flow, steps
    return max_flow, flow

# Dictionnaire des algorithmes disponibles
ALGORITHMS = {
    'ford_fulkerson': {
        'name': 'Ford-Fulkerson',
        'function': ford_fulkerson,
        'description': 'Algorithme classique de flot maximal'
    },
    'manuel_bloch': {
        'name': 'Manuel Bloch',
        'function': lambda g, s, t, trace_steps: manuel_bloch_complete_flow(g, s, t, trace_steps),
        'description': 'Recherche d\'un flot complet'
    },
    'manuel_bloch_ff': {
        'name': 'Manuel Bloch + Ford-Fulkerson',
        'function': manuel_bloch_plus_ford_fulkerson,
        'description': 'Flot complet (Manuel Bloch) puis flot maximal (Ford-Fulkerson)'
    }
}