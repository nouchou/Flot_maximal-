# utils.py - Nouveau fichier pour les fonctions utilitaires

from collections import defaultdict
from .models import Edge, Network, Solution
import json

def transform_multi_source_sink(network):
    """
    Transforme un réseau avec sources/puits multiples en ajoutant une super-source et un super-puits.
    
    Args:
        network: L'objet Network à transformer
        
    Returns:
        dict: Graphe transformé avec super-source 's' et super-puits 't'
    """
    edges = Edge.objects.filter(network=network)
    sources = network.sources.split(',') if network.sources else [network.source_node]
    sinks = network.sinks.split(',') if network.sinks else [network.sink_node]
    
    # Créer le graphe de base
    graph = defaultdict(dict)
    
    # Ajouter les arcs originaux
    for edge in edges:
        graph[edge.from_node][edge.to_node] = edge.capacity
        # S'assurer que les nœuds cibles existent dans le graphe
        if edge.to_node not in graph:
            graph[edge.to_node] = {}
    
    # Ajouter la super-source s et connecter à toutes les sources
    for source in sources:
        # Si une capacité de source est spécifiée dans le modèle, l'utiliser
        capacity = network.source_capacities.get(source, float('inf')) if hasattr(network, 'source_capacities') else float('inf')
        graph['s'][source] = capacity
    
    # Ajouter le super-puits t et connecter depuis tous les puits
    for sink in sinks:
        # Si une demande de puits est spécifiée dans le modèle, l'utiliser
        capacity = network.sink_demands.get(sink, float('inf')) if hasattr(network, 'sink_demands') else float('inf')
        graph[sink]['t'] = capacity
    
    return graph

def identify_bottlenecks(network, flow_data):
    """
    Identifie les arcs qui sont des goulots d'étranglement dans le réseau.
    
    Args:
        network: L'objet Network
        flow_data: Données de flot calculées
        
    Returns:
        list: Liste des arcs qui sont à pleine capacité
    """
    edges = Edge.objects.filter(network=network)
    bottlenecks = []
    
    for edge in edges:
        from_node = edge.from_node
        to_node = edge.to_node
        
        # Vérifier si l'arc est à pleine capacité
        if (from_node in flow_data and 
            to_node in flow_data[from_node] and 
            abs(flow_data[from_node][to_node] - edge.capacity) < 1e-6):
            bottlenecks.append({
                'from': from_node,
                'to': to_node,
                'capacity': edge.capacity,
                'flow': flow_data[from_node][to_node]
            })
    
    return bottlenecks

def simulate_capacity_change(network, changes):
    """
    Simule l'effet de la modification des capacités sur le flot maximal.
    
    Args:
        network: L'objet Network
        changes: Dict avec des paires (from_node, to_node) comme clés et nouvelles capacités comme valeurs
        
    Returns:
        tuple: (max_flow, flow_data) avec le nouveau flot maximal calculé
    """
    from .algorithms import convert_edges_to_graph, ALGORITHMS
    
    # Obtenir le graphe original
    edges = list(network.get_edge_data())
    
    # Appliquer les changements temporaires
    modified_edges = []
    for edge in edges:
        from_node, to_node, capacity = edge
        key = (from_node, to_node)
        
        if key in changes:
            modified_edges.append((from_node, to_node, changes[key]))
        else:
            modified_edges.append(edge)
    
    # Créer le graphe modifié
    graph = convert_edges_to_graph(modified_edges)
    
    # Si le réseau a des sources/puits multiples, transformer le graphe
    if network.has_multiple_sources_sinks():
        graph = transform_multi_source_sink(network)
    
    # Calculer le flot maximal avec l'algorithme Dinic
    max_flow, flow = ALGORITHMS['dinic']['function'](graph, 's', 't')
    
    return max_flow, flow

def optimal_capacity_increase(network, target_flow, edge_candidates):
    """
    Trouve la combinaison optimale d'augmentations de capacité pour atteindre un flot cible.
    
    Args:
        network: L'objet Network
        target_flow: Valeur de flot à atteindre
        edge_candidates: Liste de tuples (from_node, to_node) des arcs candidats à l'amélioration
        
    Returns:
        dict: Capacités optimales à fixer pour chaque arc candidat
    """
    from .algorithms import convert_edges_to_graph, ALGORITHMS
    
    # Calculer le flot maximal actuel
    edges = network.get_edge_data()
    graph = convert_edges_to_graph(edges)
    
    if network.has_multiple_sources_sinks():
        graph = transform_multi_source_sink(network)
    
    current_max_flow, _ = ALGORITHMS['dinic']['function'](graph, 's', 't')
    
    if current_max_flow >= target_flow:
        return {}  # Le flot cible est déjà atteint
    
    # Obtenir les capacités actuelles des arcs candidats
    edge_data = {(e.from_node, e.to_node): e.capacity for e in Edge.objects.filter(network=network)}
    
    # Initialiser les capacités optimales aux valeurs actuelles
    optimal_capacities = {edge: edge_data.get(edge, 0) for edge in edge_candidates}
    
    # Augmenter progressivement chaque arc candidat jusqu'à atteindre le flot cible
    improvement_needed = True
    increment = 1.0  # Incrément initial
    
    while improvement_needed and increment >= 0.1:
        improvement_made = False
        
        for edge in edge_candidates:
            # Augmenter temporairement la capacité
            changes = {e: optimal_capacities[e] for e in edge_candidates}
            changes[edge] += increment
            
            # Simuler le changement
            new_max_flow, _ = simulate_capacity_change(network, changes)
            
            if new_max_flow > current_max_flow:
                # Mettre à jour la capacité optimale
                optimal_capacities[edge] += increment
                current_max_flow = new_max_flow
                improvement_made = True
                
                # Vérifier si le flot cible est atteint
                if current_max_flow >= target_flow:
                    improvement_needed = False
                    break
        
        # Si aucune amélioration avec l'incrément actuel, réduire l'incrément
        if not improvement_made:
            increment /= 2
    
    return optimal_capacities