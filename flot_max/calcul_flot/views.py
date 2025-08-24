from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.forms import formset_factory
from django.http import HttpResponse, JsonResponse
import json
from django.views.decorators.http import require_http_methods
from django.core.exceptions import ValidationError
from collections import defaultdict
from django.urls import reverse

from .models import Network, Edge, Solution
from .models import Network, Edge, Solution, Scenario
from .forms import (
    NetworkForm, EdgeForm, EdgeFormSet, BulkEdgeForm, 
    MultiSourceSinkForm, ScenarioForm, EdgeModificationForm, SimulationForm
)
from .algorithms import convert_edges_to_graph, ALGORITHMS
from .algorithms import convert_edges_to_graph, ALGORITHMS
from .algorithms import ford_fulkerson, manuel_bloch_complete_flow
from .utils import (
    transform_multi_source_sink, identify_bottlenecks,
    simulate_capacity_change, optimal_capacity_increase
)
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

from django.views.decorators.http import require_POST, require_http_methods

def index(request):
    networks = Network.objects.all()
    networks_resolus = sum(1 for n in networks if n.solutions.exists())
    return render(request, 'calcul_flot/index.html', {
        'networks': networks,
        'networks_resolus': networks_resolus,
    })

def create_network(request):
    if request.method == 'POST':
        network_form = NetworkForm(request.POST)
        if network_form.is_valid():
            network = network_form.save()
            messages.success(request, f'Le réseau "{network.name}" a été créé avec succès.')
            return redirect('calcul_flot:edit_network', network_id=network.id)
    else:
        network_form = NetworkForm()
    return render(request, 'calcul_flot/create_network.html', {'network_form': network_form})

def edit_network(request, network_id):
    network = get_object_or_404(Network, id=network_id)
    edges = Edge.objects.filter(network=network)
    if request.method == 'POST':
        network_form = NetworkForm(request.POST, instance=network)
        bulk_edge_form = BulkEdgeForm(request.POST)
        if 'save_network' in request.POST and network_form.is_valid():
            network_form.save()
            messages.success(request, f'Le réseau "{network.name}" a été mis à jour.')
        elif 'add_edges' in request.POST and bulk_edge_form.is_valid():
            edges_text = bulk_edge_form.cleaned_data['edges_text']
            if edges_text:
                lines = edges_text.strip().split('\n')
                for line in lines:
                    parts = line.strip().split()
                    if len(parts) == 3:
                        try:
                            from_node = parts[0]
                            to_node = parts[1]
                            capacity = float(parts[2])
                            Edge.objects.update_or_create(
                                network=network, from_node=from_node, to_node=to_node,
                                defaults={'capacity': capacity}
                            )
                        except (ValueError, IndexError):
                            messages.error(request, f'Erreur dans la ligne: {line}')
                messages.success(request, 'Arcs ajoutés/modifiés avec succès.')
        return redirect('calcul_flot:edit_network', network_id=network.id)
    else:
        network_form = NetworkForm(instance=network)
        edge_form = EdgeForm()
        bulk_edge_form = BulkEdgeForm()
    return render(request, 'calcul_flot/edit_network.html', {'network': network, 'network_form': network_form, 'edge_form': edge_form, 'bulk_edge_form': bulk_edge_form, 'edges': edges})

def view_network(request, network_id):
    network = get_object_or_404(Network, id=network_id)
    edges = Edge.objects.filter(network=network)
    solutions = Solution.objects.filter(network=network).order_by('-created_at')
    latest_solution = solutions.first()
    
    # Préparer les données pour vis.js
    nodes_data = []
    edges_data = []
    
    # Ajouter les nœuds
    all_nodes = set()
    for edge in edges:
        all_nodes.add(edge.from_node)
        all_nodes.add(edge.to_node)
    
    for node in all_nodes:
        color = {
            'background': '#4CAF50' if node == network.source_node else '#f44336' if node == network.sink_node else '#2196F3',
            'border': '#388E3C' if node == network.source_node else '#d32f2f' if node == network.sink_node else '#1976D2'
        }
        nodes_data.append({
            'id': node,
            'label': node,
            'color': color
        })
    
    # Correction : utiliser l'ID Django pour chaque arc
    for edge in edges:
        edges_data.append({
            'id': edge.id,  # ID Django
            'from': edge.from_node,
            'to': edge.to_node,
            'capacity': edge.capacity,
            'label': f'0/{edge.capacity}'
        })
    
    # Préparer les données de flot si une solution existe
    flow_data = {}
    if latest_solution and latest_solution.flow_data:
        try:
            flow_data = json.loads(latest_solution.flow_data)
        except json.JSONDecodeError:
            pass

    context = {
        'network': network,
        'edges': edges,
        'solutions': solutions,
        'latest_solution': latest_solution,
        'nodes_json': json.dumps(nodes_data),
        'edges_json': json.dumps(edges_data),
        'flow_data': json.dumps(flow_data)
    }
    
    return render(request, 'calcul_flot/view_network.html', context)

def delete_network(request, network_id):
    network = get_object_or_404(Network, id=network_id)
    
    if request.method == 'POST':
        network_name = network.name
        network.delete()
        messages.success(request, f'Le réseau "{network_name}" a été supprimé.')
        return redirect('calcul_flot:index')
    
    return render(request, 'calcul_flot/delete_network.html', {'network': network})

def solve_max_flow(request, network_id):
    if request.method == 'POST':
        try:
            network = get_object_or_404(Network, id=network_id)
            edges = Edge.objects.filter(network=network)
            if not edges.exists():
                return JsonResponse({
                    'success': False, 
                    'error': 'Le réseau ne contient aucun arc'
                })
            edge_list = [(edge.from_node, edge.to_node, float(edge.capacity)) for edge in edges]
            graph = convert_edges_to_graph(edge_list)
            data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
            algorithm_key = data.get('algorithm', 'ford_fulkerson')
            algorithm = ALGORITHMS.get(algorithm_key)
            if not algorithm:
                return JsonResponse({'success': False, 'error': 'Algorithme non reconnu'})

            # --- Correction : utiliser la méthode combinée si demandée ---
            if algorithm_key == 'manuel_bloch_ff':
                max_flow_value, flow, steps = ALGORITHMS['manuel_bloch_ff']['function'](
                    graph,
                    network.source_node,
                    network.sink_node,
                    trace_steps=True
                )
            else:
                max_flow_value, flow, steps = algorithm['function'](
                    graph,
                    network.source_node,
                    network.sink_node,
                    trace_steps=True
                )

            solution = Solution.objects.create(
                network=network,
                max_flow_value=max_flow_value,
                flow_data=json.dumps(flow),
                steps_data=json.dumps(steps)
            )
            # ...existing code for preparing nodes_data/edges_data if needed...
            return JsonResponse({
                'success': True,
                'redirect_url': reverse('calcul_flot:view_network', args=[network.id]),
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            })
    return JsonResponse({'success': False, 'error': 'Méthode non autorisée'})

@require_http_methods(["PUT"])
def update_edge(request, edge_id):
    try:
        edge = get_object_or_404(Edge, id=edge_id)
        data = json.loads(request.body)
        old_capacity = edge.capacity
        
        # Mettre à jour la capacité
        edge.capacity = float(data['capacity'])
        edge.save()
        
        # Recalculer le flot maximal
        network = edge.network
        edges = network.get_edge_data()
        
        # Utiliser l'algorithme existant
        max_flow_value, flow, steps = ALGORITHMS['ford_fulkerson']['function'](
            edges, 
            network.source_node, 
            network.sink_node, 
            trace_steps=True
        )

        # Créer nouvelle solution
        solution = Solution.objects.create(
            network=network,
            max_flow_value=max_flow_value,
            flow_data=json.dumps(flow),
            steps_data=json.dumps(steps),
            algorithm='ford_fulkerson'
        )

        return JsonResponse({
            'success': True,
            'edge': {
                'id': edge.id,
                'from_node': edge.from_node,
                'to_node': edge.to_node,
                'old_capacity': old_capacity,
                'new_capacity': edge.capacity
            },
            'solution': {
                'id': solution.id,
                'max_flow': max_flow_value,
                'flow_data': flow
            }
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def calculate_new_solution(network):
    """Helper pour recalculer une solution après modification"""
    edges = network.get_edge_data()
    algorithm = ALGORITHMS['ford_fulkerson']
    max_flow_value, flow, steps = algorithm["function"](
        edges, 
        network.source_node, 
        network.sink_node, 
        trace_steps=True
    )
    
    return Solution.objects.create(
        network=network,
        max_flow_value=max_flow_value,
        flow_data=json.dumps(flow),
        steps_data=json.dumps(steps),
        algorithm='ford_fulkerson'
    )

def view_solution_steps(request, solution_id):
    """Vue pour afficher les étapes d'une solution"""
    solution = get_object_or_404(Solution, id=solution_id)
    network = solution.network

    if not solution.steps_data:
        messages.warning(request, "Cette solution n'a pas d'étapes enregistrées.")
        return redirect('calcul_flot:view_network', network_id=network.id)

    # Récupérer les nœuds et les arcs
    edges = Edge.objects.filter(network=network)
    nodes = set()
    edges_data = []
    nodes_data = []

    # Préparer les données pour le graphe
    for edge in edges:
        nodes.add(edge.from_node)
        nodes.add(edge.to_node)
        edges_data.append({
            'id': f"{edge.from_node}_{edge.to_node}",
            'from': edge.from_node,
            'to': edge.to_node,
            'label': f"0/{edge.capacity}",
            'capacity': edge.capacity
        })

    for node in nodes:
        color = {
            'background': '#4CAF50' if node == network.source_node else '#f44336' if node == network.sink_node else '#2196F3',
            'border': '#388E3C' if node == network.source_node else '#d32f2f' if node == network.sink_node else '#1976D2'
        }
        nodes_data.append({
            'id': node,
            'label': node,
            'color': color
        })

    context = {
        'network': network,
        'solution': solution,
        'steps': solution.steps_data,  # Les étapes en JSON
        'nodes_json': json.dumps(nodes_data),
        'edges_json': json.dumps(edges_data)
    }

    return render(request, 'calcul_flot/view_solution_steps.html', context)

def prepare_network_data_for_vis(network, solution=None):
    """
    Prépare les données du réseau pour la visualisation avec vis.js
    """
    edges = Edge.objects.filter(network=network)
    
    # Récupérer tous les nœuds uniques
    nodes = set()
    edges_data = []
    
    for edge in edges:
        nodes.add(edge.from_node)
        nodes.add(edge.to_node)
        edges_data.append({
            'id': f"{edge.from_node}_{edge.to_node}",
            'from': edge.from_node,
            'to': edge.to_node,
            'capacity': edge.capacity,
            'label': f"0/{edge.capacity}",
            'arrows': {
                'to': {
                    'enabled': True,  # Corrigé : true -> True
                    'type': 'arrow',
                    'scaleFactor': 1.5
                }
            },
            'physics': True,  # Corrigé : true -> True
            'smooth': {
                'enabled': True,  # Corrigé : true -> True
                'type': 'curvedCW',
                'roundness': 0.2
            },
            'color': {
                'color': '#848484',
                'highlight': '#2B7CE9',
                'hover': '#2B7CE9'
            },
            'width': 2,
            'font': {
                'align': 'middle',
                'size': 14,
                'face': 'arial',
                'background': 'white',
                'strokeWidth': 2,
                'strokeColor': 'white'
            }
        })
    
    # Positions des nœuds
    positions = calculate_node_positions(nodes, network)
    
    nodes_data = [{
        'id': node,
        'label': node,
        'x': positions.get(node, {}).get('x', 0),
        'y': positions.get(node, {}).get('y', 0),
        'color': {
            'background': '#4CAF50' if node == network.source_node else '#f44336' if node == network.sink_node else '#2196F3',
            'border': '#2E7D32' if node == network.source_node else '#b71c1c' if node == network.sink_node else '#0D47A1',
            'highlight': {
                'background': '#66BB6A' if node == network.source_node else '#EF5350' if node == network.sink_node else '#42A5F5',
                'border': '#388E3C' if node == network.source_node else '#C62828' if node == network.sink_node else '#1976D2'
            },
            'hover': {
                'background': '#81C784' if node == network.source_node else '#E57373' if node == network.sink_node else '#64B5F6',
                'border': '#43A047' if node == network.source_node else '#D32F2F' if node == network.sink_node else '#1E88E5'
            }
        },
        'font': {
            'color': 'white',
            'size': 20,
            'face': 'arial',
            'strokeWidth': 2,
            'strokeColor': '#ffffff'
        },
        'shape': 'circle',
        'size': 35,
        'borderWidth': 3,
        'shadow': True  # Corrigé : true -> True
    } for node in nodes]
    
    return {
        'nodes': nodes_data,
        'edges': edges_data,
        'flow': solution.flow_data if solution else {}
    }

def calculate_node_positions(nodes, network):
    """Calcule les positions optimales des nœuds"""
    positions = {}
    width = 800
    height = 600
    padding = 50
    
    # Identifier les types de nœuds
    source = network.source_node
    sink = network.sink_node
    intermediates = [n for n in nodes if n not in (source, sink)]
    
    # Positionner la source à gauche
    positions[source] = {
        'x': padding,
        'y': height / 2
    }
    
    # Positionner le puits à droite
    positions[sink] = {
        'x': width - padding,
        'y': height / 2
    }
    
    # Positionner les nœuds intermédiaires
    if intermediates:
        x_step = (width - 2 * padding) / (len(intermediates) + 1)
        for i, node in enumerate(intermediates):
            positions[node] = {
                'x': padding + (i + 1) * x_step,
                'y': height / 2 + ((-1) ** i) * (height / 4)  # Alternance haut/bas
            }
    
    return positions


# Nouvelle vue AJAX pour obtenir les données du réseau en temps réel
def get_network_data_ajax(request, network_id):
    """
    Vue AJAX pour récupérer les données du réseau formatées pour vis.js
    """
    if request.method == 'GET':
        network = get_object_or_404(Network, id=network_id)
        solution_id = request.GET.get('solution_id')
        
        solution = None
        if solution_id:
            try:
                solution = Solution.objects.get(id=solution_id, network=network)
            except Solution.DoesNotExist:
                pass
        else:
            solution = Solution.objects.filter(network=network).order_by('-created_at').first()
        
        vis_data = prepare_network_data_for_vis(network, solution)
        
        # Ajouter des métadonnées
        vis_data['meta'] = {
            'network_id': network.id,
            'network_name': network.name,
            'source_node': network.source_node,
            'sink_node': network.sink_node,
            'max_flow': solution.max_flow_value if solution else None,
            'has_solution': solution is not None,
            'solution_date': solution.created_at.isoformat() if solution else None
        }
        
        return JsonResponse(vis_data)
    
    return JsonResponse({'error': 'Method not allowed'}, status=405)

# Vue pour l'animation des étapes
def get_solution_steps_ajax(request, solution_id):
    """
    Vue AJAX pour récupérer les étapes d'une solution
    """
    if request.method == 'GET':
        solution = get_object_or_404(Solution, id=solution_id)
        
        if not solution.steps_data:
            return JsonResponse({'steps': [], 'message': 'Aucune étape disponible'})
        
        try:
            steps = json.loads(solution.steps_data)
            
            # Formater les étapes pour l'interface
            formatted_steps = []
            for i, step in enumerate(steps):
                formatted_step = {
                    'step_number': i + 1,
                    'type': step.get('type', 'unknown'),
                    'flow_value': step.get('flow_value', 0),
                    'flow_data': step.get('flow', {}),
                    'augmenting_path': step.get('augmenting_path', []),
                    'path_flow': step.get('path_flow', 0),
                    'description': get_step_description(step)
                }
                formatted_steps.append(formatted_step)
            
            return JsonResponse({
                'steps': formatted_steps,
                'total_steps': len(formatted_steps),
                'network_id': solution.network.id,
                'max_flow': solution.max_flow_value
            })
            
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Données d\'étapes invalides'}, status=400)
    
    return JsonResponse({'error': 'Method not allowed'}, status=405)

def get_step_description(step):
    """
    Génère une description textuelle pour une étape
    """
    step_type = step.get('type', 'unknown')
    flow_value = step.get('flow_value', 0)
    path_flow = step.get('path_flow', 0)
    
    if step_type == 'bloch_step':
        desc = f"Manuel Bloch - Flot actuel: {flow_value}"
        if path_flow > 0:
            desc += f", Augmentation: {path_flow}"
        remaining = step.get('remaining_capacity')
        if remaining is not None:
            desc += f", Capacité restante: {remaining}"
    elif step_type == 'ff_step':
        desc = f"Ford-Fulkerson - Flot actuel: {flow_value}"
        if path_flow > 0:
            desc += f", Augmentation: {path_flow}"
        iteration = step.get('iteration')
        if iteration:
            desc += f" (Itération {iteration})"
    else:
        desc = f"Étape inconnue - Flot: {flow_value}"
    
    return desc

# Vue pour exporter les données du réseau
def export_network_data(request, network_id):
    """
    Exporte les données du réseau dans différents formats
    """
    network = get_object_or_404(Network, id=network_id)
    format_type = request.GET.get('format', 'json')
    
    if format_type == 'json':
        # Export JSON complet
        data = {
            'network': {
                'id': network.id,
                'name': network.name,
                'source_node': network.source_node,
                'sink_node': network.sink_node,
                'created_at': network.created_at.isoformat(),
            },
            'edges': [
                {
                    'from': edge.from_node,
                    'to': edge.to_node,
                    'capacity': edge.capacity
                }
                for edge in Edge.objects.filter(network=network)
            ],
            'solutions': [
                {
                    'max_flow_value': sol.max_flow_value,
                    'created_at': sol.created_at.isoformat(),
                    'flow_data': json.loads(sol.flow_data) if sol.flow_data else {}
                }
                for sol in Solution.objects.filter(network=network).order_by('-created_at')[:5]
            ]
        }
        
        response = JsonResponse(data, json_dumps_params={'indent': 2})
        response['Content-Disposition'] = f'attachment; filename="network_{network.id}_{network.name}.json"'
        return response
    
    elif format_type == 'dot':
        # Export au format DOT (Graphviz)
        edges = Edge.objects.filter(network=network)
        dot_content = f"digraph {network.name.replace(' ', '_')} {{\n"
        dot_content += f"  rankdir=LR;\n"
        dot_content += f"  node [shape=circle];\n"
        
        # Colorer les nœuds source et puits
        dot_content += f'  "{network.source_node}" [style=filled, fillcolor=lightgreen];\n'
        dot_content += f'  "{network.sink_node}" [style=filled, fillcolor=lightcoral];\n'
        
        # Ajouter les arcs
        for edge in edges:
            dot_content += f'  "{edge.from_node}" -> "{edge.to_node}" [label="{edge.capacity}"];\n'
        
        dot_content += "}\n"
        
        response = HttpResponse(dot_content, content_type='text/plain')
        response['Content-Disposition'] = f'attachment; filename="network_{network.id}_{network.name}.dot"'
        return response
    
    return JsonResponse({'error': 'Format non supporté'}, status=400)

# Vue pour comparer les solutions
def compare_solutions(request, network_id):
    """
    Compare différentes solutions pour un réseau
    """
    network = get_object_or_404(Network, id=network_id)
    solutions = Solution.objects.filter(network=network).order_by('-created_at')[:10]
    
    if request.method == 'GET':
        comparison_data = []
        
        for solution in solutions:
            flow_data = json.loads(solution.flow_data) if solution.flow_data else {}
            
            # Calculer des statistiques
            total_flow = solution.max_flow_value
            saturated_edges = 0
            total_edges = 0
            
            edges = Edge.objects.filter(network=network)
            for edge in edges:
                total_edges += 1
                flow = flow_data.get(edge.from_node, {}).get(edge.to_node, 0)
                if flow == edge.capacity and flow > 0:
                    saturated_edges += 1
            
            comparison_data.append({
                'id': solution.id,
                'max_flow': total_flow,
                'created_at': solution.created_at.isoformat(),
                'saturated_edges': saturated_edges,
                'total_edges': total_edges,
                'saturation_rate': (saturated_edges / total_edges * 100) if total_edges > 0 else 0,
                'has_steps': bool(solution.steps_data)
            })
        
        return render(request, 'calcul_flot/compare_solutions.html', {
            'network': network,
            'solutions_data': comparison_data
        })
    
    return JsonResponse({'error': 'Method not allowed'}, status=405)

def display_graph(request, network_id):
    """Vue pour afficher le graphe du réseau sous forme d'image"""
    network = get_object_or_404(Network, id=network_id)
    graph_image = network.generate_graph()

    if not graph_image:
        messages.error(request, "Impossible de générer le graphe.")
        return redirect('calcul_flot:view_network', network_id=network.id)

    return render(request, 'calcul_flot/display_graph.html', {'network': network, 'graph_image': graph_image})

def update_node_positions(request, network_id):
    """Met à jour les positions des nœuds dans le réseau"""
    if request.method == 'POST':
        try:
            network = get_object_or_404(Network, id=network_id)
            data = json.loads(request.body)
            nodes_positions = data.get('positions', {})
            
            # Mettre à jour les positions dans le modèle Edge
            for node_id, position in nodes_positions.items():
                edges = Edge.objects.filter(
                    network=network,
                    from_node=node_id
                ).update(
                    from_node_x=position.get('x', 0),
                    from_node_y=position.get('y', 0)
                )
                
                edges = Edge.objects.filter(
                    network=network,
                    to_node=node_id
                ).update(
                    to_node_x=position.get('x', 0),
                    to_node_y=position.get('y', 0)
                )
            
            return JsonResponse({
                'success': True,
                'message': 'Positions des nœuds mises à jour avec succès'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e)
            }, status=400)
            
    return JsonResponse({
        'success': False,
        'error': 'Méthode non autorisée'
    }, status=405)

@require_http_methods(["PUT"])
def update_edge(request, edge_id):
    try:
        edge = get_object_or_404(Edge, id=edge_id)
        data = json.loads(request.body)
        old_capacity = edge.capacity
        
        # Mettre à jour la capacité
        edge.capacity = float(data['capacity'])
        edge.save()
        
        # Recalculer le flot maximal
        network = edge.network
        edges = network.get_edge_data()
        
        # Utiliser l'algorithme existant
        max_flow_value, flow, steps = ALGORITHMS['ford_fulkerson']['function'](
            edges, 
            network.source_node, 
            network.sink_node, 
            trace_steps=True
        )

        # Créer nouvelle solution
        solution = Solution.objects.create(
            network=network,
            max_flow_value=max_flow_value,
            flow_data=json.dumps(flow),
            steps_data=json.dumps(steps),
            algorithm='ford_fulkerson'
        )

        return JsonResponse({
            'success': True,
            'edge': {
                'id': edge.id,
                'from_node': edge.from_node,
                'to_node': edge.to_node,
                'old_capacity': old_capacity,
                'new_capacity': edge.capacity
            },
            'solution': {
                'id': solution.id,
                'max_flow': max_flow_value,
                'flow_data': flow
            }
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500) 

def calculate_new_solution(network):
    """Helper pour recalculer une solution après modification"""
    edges = network.get_edge_data()
    algorithm = ALGORITHMS['ford_fulkerson']
    max_flow_value, flow, steps = algorithm["function"](
        edges, 
        network.source_node, 
        network.sink_node, 
        trace_steps=True
    )
    
    return Solution.objects.create(
        network=network,
        max_flow_value=max_flow_value,
        flow_data=json.dumps(flow),
        steps_data=json.dumps(steps),
        algorithm='ford_fulkerson'
    )

@require_http_methods(["DELETE"])
def delete_edge_api(request, edge_id):
    try:
        edge = get_object_or_404(Edge, id=edge_id)
        edge.delete()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

# Ajouter ces nouvelles vues API
@require_http_methods(["GET"])
def get_max_flow_api(request, network_id):
    try:
        network = get_object_or_404(Network, id=network_id)
        solution = Solution.objects.filter(network=network).order_by('-created_at').first()
        if not solution:
            edges = network.get_edge_data()
            max_flow_value, flow, _ = ford_fulkerson(edges, network.source_node, network.sink_node, trace_steps=False)
            stats = calculate_flow_stats(network, flow, max_flow_value)
        else:
            flow = json.loads(solution.flow_data)
            max_flow_value = solution.max_flow_value
            stats = calculate_flow_stats(network, flow, max_flow_value)
        return JsonResponse({
            'success': True,
            'max_flow_value': max_flow_value,
            'flow': flow,
            'stats': stats
        })
    except Exception as e:
        import traceback
        return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=500)

@require_http_methods(["GET"])
def get_complete_flow_api(request, network_id):
    try:
        network = get_object_or_404(Network, id=network_id)
        edges = network.get_edge_data()
        from .algorithms import convert_edges_to_graph
        graph = convert_edges_to_graph(edges)
        flow_value, flow = manuel_bloch_complete_flow(graph, network.source_node, network.sink_node, trace_steps=False)
        stats = calculate_flow_stats(network, flow, flow_value)
        return JsonResponse({
            'success': True,
            'flow_value': flow_value,
            'flow': flow,
            'stats': stats
        })
    except Exception as e:
        import traceback
        return JsonResponse({'error': str(e), 'trace': traceback.format_exc()}, status=500)

def calculate_flow_stats(network, flow, flow_value):
    edges = Edge.objects.filter(network=network)
    total_capacity = sum(edge.capacity for edge in edges)
    used_edges = sum(1 for u in flow for v in flow[u] if flow[u][v] > 0)
    saturated_edges = sum(1 for edge in edges if flow.get(edge.from_node, {}).get(edge.to_node, 0) == edge.capacity)
    
    return {
        'total_flow': flow_value,
        'total_capacity': total_capacity,
        'used_edges': used_edges,
        'unused_edges': edges.count() - used_edges,
        'saturated_edges': saturated_edges,
        'usage_rate': round((flow_value / total_capacity * 100), 2) if total_capacity > 0 else 0
    }



@require_POST
@csrf_exempt
def api_add_edge(request, network_id):
    import json
    from .models import Edge, Network
    try:
        data = json.loads(request.body)
        from_node = data.get('from_node')
        to_node = data.get('to_node')
        capacity = data.get('capacity')
        network = Network.objects.get(id=network_id)
        edge, created = Edge.objects.get_or_create(
            network=network,
            from_node=from_node,
            to_node=to_node,
            defaults={'capacity': capacity}
        )
        if not created:
            edge.capacity = capacity
            edge.save()
        return JsonResponse({'success': True, 'edge_id': edge.id})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

@require_http_methods(["PUT"])
@csrf_exempt
def api_update_edge(request, edge_id):
    import json
    from .models import Edge
    try:
        edge = Edge.objects.get(id=edge_id)
        data = json.loads(request.body)
        capacity = data.get('capacity')
        edge.capacity = capacity
        edge.save()
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)

@require_http_methods(["DELETE"])
@csrf_exempt
def api_delete_edge(request, edge_id):
    from .models import Edge
    try:
        # Correction : s'assurer que edge_id est bien un entier
        if not str(edge_id).isdigit():
            return JsonResponse({'error': "ID d'arc invalide pour la suppression"}, status=400)
        edge = Edge.objects.get(id=edge_id)
        edge.delete()
        return JsonResponse({'success': True})
    except Edge.DoesNotExist:
        return JsonResponse({'error': "Arc non trouvé"}, status=404)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=400)