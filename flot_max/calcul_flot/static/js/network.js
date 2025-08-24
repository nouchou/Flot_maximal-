class NetworkManager {
    constructor(container, options = {}) {
        this.container = container;
        this.network = null;
        this.data = {
            nodes: new vis.DataSet(),
            edges: new vis.DataSet()
        };
        this.options = {
            ...NetworkManager.defaultOptions,
            ...options
        };
        this.initialize();
    }

    static defaultOptions = {
        nodes: {
            shape: 'circle',
            size: 30,
            font: { size: 16, color: '#ffffff' },
            color: {
                border: '#2B7CE9',
                background: '#97C2FC'
            }
        },
        edges: {
            arrows: 'to',
            font: { align: 'middle' },
            width: 2,
            color: {
                color: '#848484',
                highlight: '#848484',
                hover: '#848484'
            }
        },
        physics: false
    };

    initialize() {
        this.network = new vis.Network(
            this.container,
            this.data,
            this.options
        );
        this.setupEventListeners();
    }

    setupEventListeners() {
        this.network.on('doubleClick', this.handleEdgeDoubleClick.bind(this));
    }

    async handleEdgeDoubleClick(params) {
        if (params.edges.length === 1) {
            const edgeId = params.edges[0];
            const edge = this.data.edges.get(edgeId);
            
            const newCapacity = prompt('Nouvelle capacité :', edge.capacity);
            if (newCapacity !== null) {
                await this.updateEdge(edge.id, parseFloat(newCapacity));
            }
        }
    }

    async updateEdge(edgeId, newCapacity) {
        try {
            const response = await fetch(`/api/edge/${edgeId}/update/`, {
                method: 'PUT',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': this.getCsrfToken()
                },
                body: JSON.stringify({ capacity: newCapacity })
            });

            if (!response.ok) throw new Error('Erreur de mise à jour');
            
            const data = await response.json();
            this.updateDisplay(data);
            
        } catch (error) {
            console.error('Erreur:', error);
            alert('Erreur lors de la mise à jour');
        }
    }

    async deleteEdge(edgeId) {
        try {
            const response = await fetch(`/api/edge/${edgeId}/delete/`, {
                method: 'DELETE',
                headers: {
                    'X-CSRFToken': this.getCsrfToken()
                }
            });

            if (!response.ok) throw new Error('Erreur de suppression');
            
            const data = await response.json();
            
            // Mettre à jour l'affichage
            this.data.edges.remove(edgeId);
            this.updateStats(data.new_solution);
            
            // Notification
            this.showNotification('Arc supprimé avec succès', 'success');
            
        } catch (error) {
            console.error('Erreur:', error);
            this.showNotification('Erreur lors de la suppression', 'danger');
        }
    }

    showNotification(message, type = 'info') {
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert alert-${type} alert-dismissible fade show`;
        alertDiv.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        
        this.container.insertAdjacentElement('beforebegin', alertDiv);
        setTimeout(() => alertDiv.remove(), 5000);
    }

    updateDisplay(data) {
        // Mettre à jour les arcs
        this.data.edges.update(data.network_data.edges);
        
        // Mettre à jour les statistiques
        this.updateStats(data.solution);
        
        // Mettre à jour la visualisation
        this.network.fit();
    }

    updateStats(solution) {
        document.getElementById('max-flow-value').textContent = solution.max_flow_value;
        // Autres mises à jour des statistiques...
    }

    getCsrfToken() {
        return document.querySelector('[name=csrfmiddlewaretoken]').value;
    }
}

// Initialisation
document.addEventListener('DOMContentLoaded', () => {
    const container = document.getElementById('network-container');
    if (container) {
        window.networkManager = new NetworkManager(container);
    }
});
