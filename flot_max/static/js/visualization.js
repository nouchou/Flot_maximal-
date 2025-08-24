class FlowVisualization {
    constructor(containerId, data) {
        this.container = document.getElementById(containerId);
        this.data = data;
        this.currentStep = 0;
        this.isPlaying = false;
        this.playbackSpeed = 3;
        this.network = null;
        
        this.initializeNetwork();
        this.initializeControls();
        
        this.bindKeyboardShortcuts();
    }

    initializeNetwork() {
        // Configuration vis.js avec accessibilité améliorée
        const options = {
            nodes: {
                shape: 'circle',
                size: 30,
                font: {
                    size: 16,
                    color: '#ffffff'
                },
                borderWidth: 2,
                shadow: true
            },
            edges: {
                arrows: 'to',
                smooth: {
                    type: 'cubicBezier',
                    roundness: 0.5
                },
                font: {
                    align: 'middle',
                    size: 12
                },
                color: {
                    inherit: false,
                    color: '#666666',
                    highlight: '#1a73e8'
                }
            },
            interaction: {
                hover: true,
                tooltipDelay: 200,
                keyboard: true,
                zoomView: true
            }
        };

        this.network = new vis.Network(this.container, this.data, options);
    }

    initializeControls() {
        // Gestion des contrôles avec feedback visuel
        document.getElementById('playPause').addEventListener('click', () => this.togglePlay());
        document.getElementById('nextStep').addEventListener('click', () => this.nextStep());
        document.getElementById('prevStep').addEventListener('click', () => this.previousStep());
        document.getElementById('speedControl').addEventListener('input', (e) => {
            this.playbackSpeed = parseInt(e.target.value);
            this.updateSpeedIndicator();
        });
    }

    bindKeyboardShortcuts() {
        document.addEventListener('keydown', (e) => {
            switch(e.key) {
                case ' ':
                    e.preventDefault();
                    this.togglePlay();
                    break;
                case 'ArrowLeft':
                    this.previousStep();
                    break;
                case 'ArrowRight':
                    this.nextStep();
                    break;
            }
        });
    }

    updateVisualization() {
        // Mise à jour avec animation fluide
        const step = this.data.steps[this.currentStep];
        
        // Mettre à jour les flots
        this.updateFlows(step.flows);
        
        // Mettre à jour les indicateurs
        document.getElementById('flowValue').textContent = step.flow_value;
        document.getElementById('currentStep').textContent = this.currentStep + 1;
        document.getElementById('stepDescription').innerHTML = this.generateStepDescription(step);
        
        // Mettre à jour la barre de progression
        const progress = ((this.currentStep + 1) / this.data.steps.length) * 100;
        document.querySelector('.progress-bar').style.width = `${progress}%`;
    }

    togglePlay() {
        this.isPlaying = !this.isPlaying;
        document.getElementById('playPause').textContent = this.isPlaying ? 'Pause' : 'Lecture';
        
        if (this.isPlaying) {
            this.play();
        } else {
            clearInterval(this.playInterval);
        }
    }

    play() {
        this.playInterval = setInterval(() => {
            this.nextStep();
            
            // Ajuster la vitesse de lecture
            clearInterval(this.playInterval);
            this.playInterval = setInterval(() => this.nextStep(), 1000 / this.playbackSpeed);
        }, 1000 / this.playbackSpeed);
    }

    nextStep() {
        if (this.currentStep < this.data.steps.length - 1) {
            this.currentStep++;
            this.updateVisualization();
        }
    }

    previousStep() {
        if (this.currentStep > 0) {
            this.currentStep--;
            this.updateVisualization();
        }
    }

    updateSpeedIndicator() {
        document.getElementById('speedValue').textContent = this.playbackSpeed;
    }

    updateFlows(flows) {
        if (!flows) return;
        
        this.network.edges.forEach(edge => {
            const flow = flows[edge.from]?.[edge.to] || 0;
            const capacity = edge.capacity;
            
            edge.label = `${flow}/${capacity}`;
            edge.width = flow === capacity ? 3 : (flow > 0 ? 2 : 1);
            edge.color = {
                color: flow === capacity ? '#dc3545' : // Rouge si saturé
                       flow > 0 ? '#198754' : // Vert si utilisé
                       '#6c757d' // Gris si non utilisé
            };
            
            this.network.body.data.edges.update(edge);
        });
    }

    showMaxFlow() {
        fetch(`/api/network/${this.networkId}/max-flow/`)
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    this.updateFlows(data.flow);
                    this.updateStats(data.stats);
                    this.currentStep = this.data.steps.length - 1;
                    this.updateProgress();
                }
            })
            .catch(error => console.error('Erreur:', error));
    }

    showCompleteFlow() {
        fetch(`/api/network/${this.networkId}/complete-flow/`)
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    this.updateFlows(data.flow);
                    this.updateStats(data.stats);
                    // Trouver l'étape du flot complet
                    const completeStep = this.data.steps.find(step => step.type === 'bloch_step');
                    if (completeStep) {
                        this.currentStep = this.data.steps.indexOf(completeStep);
                        this.updateProgress();
                    }
                }
            })
            .catch(error => console.error('Erreur:', error));
    }

    updateStats(stats) {
        if (!stats) return;
        
        const elements = {
            'flowValue': stats.total_flow,
            'usedEdges': stats.used_edges,
            'saturatedEdges': stats.saturated_edges,
            'usageRate': `${stats.usage_rate.toFixed(1)}%`
        };
        
        for (const [id, value] of Object.entries(elements)) {
            const element = document.getElementById(id);
            if (element) element.textContent = value;
        }
    }

    updateProgress() {
        document.getElementById('currentStep').textContent = this.currentStep + 1;
        const progress = ((this.currentStep + 1) / this.data.steps.length) * 100;
        document.querySelector('.progress-bar').style.width = `${progress}%`;
    }

    generateStepDescription(step) {
        // Générer une description HTML pour l'étape actuelle
        return `Étape ${this.currentStep + 1} : Flot total = ${step.flow_value}`;
    }
}

document.addEventListener("DOMContentLoaded", function() {
    // Récupérer les données du réseau depuis le template Django
    var nodesData = JSON.parse(document.getElementById('nodes-data').textContent);
    var edgesData = JSON.parse(document.getElementById('edges-data').textContent);
    var flowData = JSON.parse(document.getElementById('flow-data').textContent || '{}');
    
    // Formater les données pour vis.js
    var nodes = new vis.DataSet(
        nodesData.map(function(node) {
            var isSource = node.id === sourceNode;
            var isSink = node.id === sinkNode;
            
            return {
                id: node.id,
                label: node.id,
                color: {
                    background: isSource ? '#4CAF50' : (isSink ? '#f44336' : '#2196F3'),
                    border: isSource ? '#2E7D32' : (isSink ? '#b71c1c' : '#0D47A1'),
                    highlight: {
                        background: isSource ? '#4CAF50' : (isSink ? '#f44336' : '#2196F3'),
                        border: isSource ? '#2E7D32' : (isSink ? '#b71c1c' : '#0D47A1')
                    }
                },
                font: { color: '#ffffff' }
            };
        })
    );
    
    // Formater les arcs avec les informations de flot
    var edges = new vis.DataSet(
        edgesData.map(function(edge) {
            var flow = 0;
            if (flowData[edge.from] && flowData[edge.from][edge.to]) {
                flow = flowData[edge.from][edge.to];
            }
            
            var isSaturated = (flow === edge.capacity && flow > 0);
            
            return {
                id: edge.id,
                from: edge.from,
                to: edge.to,
                label: flow + '/' + edge.capacity,
                title: 'De: ' + edge.from + ', Vers: ' + edge.to + 
                       '<br>Flot: ' + flow + ', Capacité: ' + edge.capacity,
                capacity: edge.capacity,
                arrows: {
                    to: { enabled: true, scaleFactor: 1 }
                },
                color: isSaturated ? 
                    { color: '#ff0000', highlight: '#ff0000' } : 
                    { color: '#848484', highlight: '#848484' },
                width: isSaturated ? 4 : 3,
                smooth: {
                    type: 'curvedCW',
                    roundness: 0.2
                }
            };
        })
    );
    
    // Options de configuration du réseau
    var options = {
        nodes: {
            shape: 'circle',
            size: 30,
            font: {
                size: 16,
                color: '#000000'
            },
            borderWidth: 2,
            shadow: true
        },
        edges: {
            font: {
                size: 12,
                align: 'middle'
            },
            shadow: true
        },
        physics: {
            enabled: true,
            barnesHut: {
                gravitationalConstant: -2000,
                centralGravity: 0.3,
                springLength: 95,
                springConstant: 0.04
            },
            stabilization: {
                iterations: 1000
            }
        },
        interaction: {
            hover: true,
            tooltipDelay: 200,
            zoomView: true,
            dragView: true
        },
        layout: {
            randomSeed: 2 // Pour une disposition plus cohérente entre les rechargements
        }
    };
    
    // Créer le réseau
    var container = document.getElementById('network-container');
    var data = {
        nodes: nodes,
        edges: edges
    };
    var network = new vis.Network(container, data, options);
    
    // Remplir le tableau des détails du flot
    function populateFlowDetails() {
        var tableBody = document.getElementById('flow-details-body');
        if (!tableBody) return;
        
        var htmlContent = '';
        
        edges.forEach(function(edge) {
            var flow = flowData[edge.from] && flowData[edge.from][edge.to] ? 
                     flowData[edge.from][edge.to] : 0;
            var isSaturated = (flow === edge.capacity && flow > 0);
            var usagePercentage = edge.capacity > 0 ? (flow / edge.capacity * 100).toFixed(1) : 0;
            
            htmlContent += '<tr class="edge-info ' + (isSaturated ? 'saturated-edge' : '') + '" ' +
                         'data-edge-id="' + edge.id + '">' +
                         '<td>' + edge.from + '</td>' +
                         '<td>' + edge.to + '</td>' +
                         '<td>' + edge.capacity + '</td>' +
                         '<td>' + flow + '</td>' +
                         '<td>' + usagePercentage + '%</td>' +
                         '<td>' + (isSaturated ? 
                                '<span class="badge bg-danger">Saturé</span>' : 
                                '<span class="badge bg-success">Disponible</span>') + '</td>' +
                         '</tr>';
        });
        
        tableBody.innerHTML = htmlContent;
        
        // Ajouter des écouteurs d'événements pour la mise en évidence des arcs
        document.querySelectorAll('.edge-info').forEach(function(row) {
            row.addEventListener('mouseover', function() {
                var edgeId = this.getAttribute('data-edge-id');
                network.selectEdges([edgeId]);
            });
            
            row.addEventListener('mouseout', function() {
                network.unselectAll();
            });
            
            row.addEventListener('click', function() {
                var edgeId = this.getAttribute('data-edge-id');
                network.selectEdges([edgeId]);
                network.focus(edgeId, {scale: 1.2, animation: true});
            });
        });
    }
    
    // Initialiser les contrôles de l'interface utilisateur
    function initUIControls() {
        // Zoom et ajustement
        document.getElementById('zoom-in').addEventListener('click', function() {
            network.moveTo({scale: network.getScale() * 1.2});
        });
        
        document.getElementById('zoom-out').addEventListener('click', function() {
            network.moveTo({scale: network.getScale() / 1.2});
        });
        
        document.getElementById('fit-screen').addEventListener('click', function() {
            network.fit();
        });
        
        // Exportation d'image
        document.getElementById('export-png').addEventListener('click', function() {
            var canvas = container.getElementsByTagName('canvas')[0];
            var image = canvas.toDataURL("image/png").replace("image/png", "image/octet-stream");
            var link = document.createElement('a');
            link.download = 'network_' + networkId + '.png';
            link.href = image;
            link.click();
        });
    }
    
    // Attendre que le réseau soit stabilisé avant d'ajuster la vue
    network.once('stabilized', function() {
        network.fit();
        populateFlowDetails();
    });
    
    // Initialiser les contrôles
    initUIControls();
    
    // Exposer le réseau globalement pour le débogage
    window.networkGraph = network;
});