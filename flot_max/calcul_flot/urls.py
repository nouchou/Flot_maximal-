from django.urls import path
from . import views

app_name = 'calcul_flot'

urlpatterns = [
    # Routes existantes
    path('', views.index, name='index'),
    path('create/', views.create_network, name='create_network'),
    path('network/<int:network_id>/', views.view_network, name='view_network'),
    path('network/<int:network_id>/edit/', views.edit_network, name='edit_network'),
    path('network/<int:network_id>/delete/', views.delete_network, name='delete_network'),
    path('network/<int:network_id>/solve/', views.solve_max_flow, name='solve_max_flow'),
   
    path('solution/<int:solution_id>/steps/', views.view_solution_steps, name='view_solution_steps'),
    
    # Nouvelles routes pour la visualisation
    path('api/network/<int:network_id>/data/', views.get_network_data_ajax, name='get_network_data_ajax'),
    path('api/solution/<int:solution_id>/steps/', views.get_solution_steps_ajax, name='get_solution_steps_ajax'),
    path('network/import/', views.export_network_data, name='import_network_data'),
    path('network/<int:network_id>/export/', views.export_network_data, name='export_network_data'),
    path('network/<int:network_id>/compare/', views.compare_solutions, name='compare_solutions'),
    path('network/<int:network_id>/update-positions/', views.update_node_positions, name='update_node_positions'),
    
    # Visualisation interactive
    path('network/<int:network_id>/graph/', views.display_graph, name='display_graph'),

    # Ajouter ces nouvelles routes pour la gestion des arcs
    path('edge/<int:edge_id>/update/', views.update_edge, name='update_edge'),
    path('edge/<int:edge_id>/delete/', views.delete_edge_api, name='delete_edge_api'),

    # API endpoints pour les flots
    path('api/network/<int:network_id>/max-flow/', views.get_max_flow_api, name='get_max_flow_api'),
    path('api/network/<int:network_id>/complete-flow/', views.get_complete_flow_api, name='get_complete_flow_api'),

    # Routes pour l'ajout, supression et la mise à jour des arcs via l'API
    path('api/network/<int:network_id>/add-edge/', views.api_add_edge, name='api_add_edge'),
    path('api/edge/<int:edge_id>/update/', views.api_update_edge, name='api_update_edge'),
    path('api/edge/<int:edge_id>/delete/', views.api_delete_edge, name='api_delete_edge'),
]