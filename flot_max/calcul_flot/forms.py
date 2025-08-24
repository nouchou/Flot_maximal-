from django import forms
from .models import Network, Edge, Scenario

class NetworkForm(forms.ModelForm):
    class Meta:
        model = Network
        fields = ['name', 'source_node', 'sink_node']
        labels = {
            'name': 'Nom du réseau',
            'source_node': 'Nœud source',
            'sink_node': 'Nœud puits',
        }

class EdgeForm(forms.ModelForm):
    class Meta:
        model = Edge
        fields = ['from_node', 'to_node', 'capacity']
        labels = {
            'from_node': 'De (nœud)',
            'to_node': 'Vers (nœud)',
            'capacity': 'Capacité',
        }

EdgeFormSet = forms.modelformset_factory(
    Edge,
    form=EdgeForm,
    extra=1,
    can_delete=True
)

class BulkEdgeForm(forms.Form):
    edges_text = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 5}),
        label="Entrée en masse (format: de vers capacité, un arc par ligne)",
        required=False
    )
class MultiSourceSinkForm(forms.Form):
    """Formulaire pour gérer les sources et puits multiples"""
    sources = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3}),
        required=False,
        help_text="Liste des nœuds sources (un par ligne). Vous pouvez spécifier une capacité après chaque nœud, séparée par un espace."
    )
    
    sinks = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3}),
        required=False,
        help_text="Liste des nœuds puits (un par ligne). Vous pouvez spécifier une demande après chaque nœud, séparée par un espace."
    )
    
    def clean_sources(self):
        data = self.cleaned_data['sources']
        sources = {}
        
        if data:
            for line in data.strip().split('\n'):
                parts = line.strip().split()
                if len(parts) >= 1:
                    node = parts[0]
                    capacity = float(parts[1]) if len(parts) > 1 else float('inf')
                    sources[node] = capacity
        
        return sources
    
    def clean_sinks(self):
        data = self.cleaned_data['sinks']
        sinks = {}
        
        if data:
            for line in data.strip().split('\n'):
                parts = line.strip().split()
                if len(parts) >= 1:
                    node = parts[0]
                    demand = float(parts[1]) if len(parts) > 1 else float('inf')
                    sinks[node] = demand
        
        return sinks

class ScenarioForm(forms.ModelForm):
    """Formulaire pour créer ou modifier un scénario"""
    class Meta:
        model = Scenario
        fields = ['name', 'description']

class EdgeModificationForm(forms.Form):
    """Formulaire pour modifier les capacités des arcs pour un scénario"""
    edge_changes = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 5}),
        required=False,
        help_text="Liste des modifications d'arcs (format: nœud_départ nœud_arrivée nouvelle_capacité, un par ligne)"
    )
    
    def clean_edge_changes(self):
        data = self.cleaned_data['edge_changes']
        changes = {}
        
        if data:
            for line in data.strip().split('\n'):
                parts = line.strip().split()
                if len(parts) == 3:
                    try:
                        from_node = parts[0]
                        to_node = parts[1]
                        capacity = float(parts[2])
                        changes[(from_node, to_node)] = capacity
                    except ValueError:
                        raise forms.ValidationError(f"Format invalide dans la ligne: {line}")
        
        return changes

class SimulationForm(forms.Form):
    """Formulaire pour exécuter une simulation avec paramètres avancés"""
    target_flow = forms.FloatField(
        label="Flot cible",
        required=False,
        help_text="Valeur de flot maximal à atteindre (laissez vide pour maximiser)"
    )
    
    candidate_edges = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 3}),
        required=False,
        help_text="Liste des arcs candidats à l'amélioration (format: nœud_départ nœud_arrivée, un par ligne)"
    )
    
    algorithm = forms.ChoiceField(
        choices=[
            ('ford_fulkerson', 'Ford-Fulkerson'),
            ('edmonds_karp', 'Edmonds-Karp'),
            ('dinic', 'Dinic')
        ],
        initial='dinic',
        label="Algorithme"
    )
    
    def clean_candidate_edges(self):
        data = self.cleaned_data['candidate_edges']
        edges = []
        
        if data:
            for line in data.strip().split('\n'):
                parts = line.strip().split()
                if len(parts) == 2:
                    edges.append((parts[0], parts[1]))
        
        return edges