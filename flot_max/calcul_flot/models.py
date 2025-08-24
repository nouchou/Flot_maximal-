import matplotlib
matplotlib.use('Agg')
from django.db import models
import json
import networkx as nx
import matplotlib.pyplot as plt
import io
import base64


class Network(models.Model):
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    node_count = models.IntegerField(default=0)
    source_node = models.CharField(max_length=50, default="0")
    sink_node = models.CharField(max_length=50, default="1")
    sources = models.CharField(max_length=255, blank=True, help_text="Liste des nœuds sources séparés par des virgules")
    sinks = models.CharField(max_length=255, blank=True, help_text="Liste des nœuds puits séparés par des virgules")
    source_capacities = models.TextField(blank=True, help_text="Capacités des sources au format JSON")
    sink_demands = models.TextField(blank=True, help_text="Demandes des puits au format JSON")
    
    def __str__(self):
        return self.name
    
    def get_edge_data(self):
        edges = Edge.objects.filter(network=self)
        return [(edge.from_node, edge.to_node, edge.capacity) for edge in edges]

    def generate_graph(self):
        """Générer un graphe et le convertir en image."""
        try:
            # Créer un nouveau graphe dirigé
            G = nx.DiGraph()
            edges = self.get_edge_data()
            
            # Vérifier si des arêtes existent
            if not edges:
                return None
                
            # Ajouter toutes les arêtes au graphe
            for from_node, to_node, capacity in edges:
                G.add_edge(from_node, to_node, capacity=capacity)
            
            # Récupérer les données de flot si une solution existe
            flow_values = {}
            solution = self.solutions.order_by('-created_at').first()
            if solution:
                try:
                    flow_data = json.loads(solution.flow_data)
                    for from_node in flow_data:
                        for to_node, flow in flow_data[from_node].items():
                            flow_values[(from_node, to_node)] = flow
                except json.JSONDecodeError:
                    flow_values = {}

            # Configuration de matplotlib
            plt.clf()  # Nettoyer la figure précédente
            plt.figure(figsize=(12, 8))
            
            # Générer la disposition du graphe
            pos = nx.spring_layout(G, k=1, iterations=50)
            
            # Dessiner les nœuds avec des couleurs différentes pour source et puits
            node_colors = ['g' if n == self.source_node 
                          else 'r' if n == self.sink_node 
                          else 'lightblue' for n in G.nodes()]
            nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=1000)
            
            # Dessiner les arêtes
            nx.draw_networkx_edges(G, pos, edge_color='gray', width=2, arrowsize=20)
            
            # Ajouter les labels des nœuds
            nx.draw_networkx_labels(G, pos, font_size=12, font_weight='bold')
            
            # Ajouter les labels des arêtes avec flot/capacité
            edge_labels = {}
            for (u, v, d) in G.edges(data=True):
                flow = flow_values.get((str(u), str(v)), 0)
                edge_labels[(u, v)] = f"{flow}/{d['capacity']}"
            nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels, font_size=10)
            
            # Sauvegarder l'image
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', bbox_inches='tight', dpi=300, 
                       facecolor='white', edgecolor='none')
            buffer.seek(0)
            image_png = buffer.getvalue()
            buffer.close()
            plt.close()
            
            # Encoder en base64 pour l'affichage HTML
            return base64.b64encode(image_png).decode('utf-8')
            
        except Exception as e:
            print(f"Erreur lors de la génération du graphe : {e}")
            return None
        
    def get_nodes_for_vis(self):
        """Prépare les nœuds pour la visualisation"""
        nodes = set([self.source_node, self.sink_node])
        for edge in self.edges.all():
            nodes.add(edge.from_node)
            nodes.add(edge.to_node)
        
        return [
            {
                'id': node,
                'label': node,
                'color': {
                    'background': '#97C2FC' if node not in [self.source_node, self.sink_node]
                    else '#4CAF50' if node == self.source_node else '#f44336'
                }
            }
            for node in nodes
        ]
    
    def get_edges_for_vis(self, flow_data):
        """Prépare les arcs pour la visualisation"""
        return [
            {
                'id': f"{edge.from_node}-{edge.to_node}",
                'from': edge.from_node,
                'to': edge.to_node,
                'label': f"{flow_data.get(edge.from_node, {}).get(edge.to_node, 0)}/{edge.capacity}",
                'color': {
                    'color': '#f44336' if flow_data.get(edge.from_node, {}).get(edge.to_node, 0) == edge.capacity
                    else '#4CAF50' if flow_data.get(edge.from_node, {}).get(edge.to_node, 0) > 0
                    else '#9E9E9E'
                },
                'width': 3 if flow_data.get(edge.from_node, {}).get(edge.to_node, 0) > 0 else 1
            }
            for edge in self.edges.all()
        ]

class Scenario(models.Model):
    """Nouveau modèle pour les scénarios d'amélioration"""
    network = models.ForeignKey(Network, on_delete=models.CASCADE, related_name='scenarios')
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    # Stocke les modifications de capacité pour ce scénario
    edge_changes = models.TextField(blank=True, help_text="Modifications des capacités au format JSON")
    
    def __str__(self):
        return f"{self.name} ({self.network.name})"
    
    def get_edge_changes(self):
        """Retourne les modifications de capacité sous forme de dictionnaire"""
        if not self.edge_changes:
            return {}
        try:
            # Le format stocké est {"from_node1,to_node1": capacity1, "from_node2,to_node2": capacity2}
            changes_dict = json.loads(self.edge_changes)
            # Convertir en format {(from_node1, to_node1): capacity1, (from_node2, to_node2): capacity2}
            return {tuple(k.split(',')): v for k, v in changes_dict.items()}
        except json.JSONDecodeError:
            return {}
    
    def set_edge_changes(self, changes):
        """Définit les modifications de capacité à partir d'un dictionnaire"""
        # Convertir du format {(from_node1, to_node1): capacity1} au format {"from_node1,to_node1": capacity1}
        changes_dict = {f"{k[0]},{k[1]}": v for k, v in changes.items()}
        self.edge_changes = json.dumps(changes_dict)
    def get_nodes(self):
        edges = self.get_edge_data()
        nodes = set()
        for u, v, _ in edges:
            nodes.add(u)
            nodes.add(v)
        return list(nodes)

class Edge(models.Model):
    network = models.ForeignKey(Network, on_delete=models.CASCADE, related_name='edges')
    from_node = models.CharField(max_length=50)
    to_node = models.CharField(max_length=50)
    capacity = models.FloatField()
    # Ajout des champs pour les coordonnées
    from_node_x = models.FloatField(default=0)
    from_node_y = models.FloatField(default=0)
    to_node_x = models.FloatField(default=0)
    to_node_y = models.FloatField(default=0)
    
    class Meta:
        unique_together = ('network', 'from_node', 'to_node')
    
    def __str__(self):
        return f"{self.from_node} -> {self.to_node} (Capacité: {self.capacity})"
    
    def clean(self):
        """Validation des données de l'arc."""
        if self.from_node == self.to_node:
            raise ValueError("Un arc ne peut pas avoir le même nœud source et destination.")
        if self.capacity <= 0:
            raise ValueError("La capacité de l'arc doit être un nombre positif.")
    
    def to_dict(self):
        """Sérialise l'arc pour l'API"""
        return {
            'id': self.id,
            'from_node': self.from_node,
            'to_node': self.to_node,
            'capacity': float(self.capacity)
        }

class Solution(models.Model):
    network = models.ForeignKey(Network, on_delete=models.CASCADE, related_name='solutions')
    max_flow_value = models.FloatField()
    flow_data = models.TextField()  # JSON representation of flow
    steps_data = models.TextField(blank=True, null=True)  # Pour stocker les étapes
    created_at = models.DateTimeField(auto_now_add=True)
    
    def get_steps_data(self):
        """Récupère et formate les données des étapes"""
        if not self.steps_data:
            return []
        try:
            raw_steps = json.loads(self.steps_data)
            formatted_steps = []
            for step in raw_steps:
                formatted_step = {
                    'type': step.get('type', 'unknown'),
                    'current_flow': step.get('flow_value', 0),
                    'flows': []
                }
                
                # Conversion du dictionnaire de flots en liste
                flow_data = step.get('flow', {})
                for from_node in flow_data:
                    for to_node, value in flow_data[from_node].items():
                        formatted_step['flows'].append({
                            'from': from_node,
                            'to': to_node,
                            'value': value,
                            'saturated': step.get('saturated_edges', []).count([from_node, to_node]) > 0
                        })
                formatted_steps.append(formatted_step)
            return formatted_steps
        except json.JSONDecodeError:
            return []
    
    def to_dict(self):
        """Sérialise la solution pour l'API"""
        return {
            'id': self.id,
            'max_flow': float(self.max_flow_value),
            'flow_data': json.loads(self.flow_data),
            'has_steps': bool(self.steps_data),
            'algorithm': self.algorithm,
            'created_at': self.created_at.isoformat()
        }