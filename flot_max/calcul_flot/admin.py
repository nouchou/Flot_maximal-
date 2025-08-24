
from django.contrib import admin
from .models import Network, Edge

class EdgeInline(admin.TabularInline):
    model = Edge
    extra = 1

@admin.register(Network)
class NetworkAdmin(admin.ModelAdmin):
    list_display = ['name', 'source_node', 'sink_node', 'created_at', 'edge_count']
    search_fields = ['name']
    readonly_fields = ['created_at', 'updated_at']
    inlines = [EdgeInline,]
    
    def edge_count(self, obj):
        return obj.edges.count()
    edge_count.short_description = "Nombre d'arcs"

@admin.register(Edge)
class EdgeAdmin(admin.ModelAdmin):
    list_display = ['network', 'from_node', 'to_node', 'capacity']