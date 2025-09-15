// WebSocket Client Integration Examples for PEP FPA Cockpit GenAI Service
// Comprehensive JavaScript examples for frontend integration with Response Review System

/**
 * IMPORTANT: Response Review System Integration Guide
 * 
 * The Response Review System uses LLM to automatically analyze query responses
 * and sends notifications via WebSocket when quality issues are detected.
 * 
 * FLOW:
 * 1. User submits query via REST API /api/v2/execute_query
 * 2. System processes query and returns response immediately  
 * 3. Background LLM review analyzes response using _create_review_prompt
 * 4. If issues found, notification sent via WebSocket to active connections
 * 5. WebSocket connection automatically closes after delivering notification
 * 
 * NOTIFICATION STRUCTURE:
 * {
 *   "type": "response_quality_alert",
 *   "subtype": "quality_issues_detected", 
 *   "conversation_id": "conversation-123",
 *   "timestamp": "2025-09-15T17:35:09.123Z",
 *   "priority": "high|medium|low",
 *   "summary": "Issues detected in your response analysis",
 *   "details": {
 *     "issues": [{
 *       "id": "issue_1",
 *       "type": "factual_inconsistency|logical_error|missing_information|query_misinterpretation|unclear_explanation",
 *       "title": "Data Accuracy Issue",
 *       "description": "Specific issue description",
 *       "severity": "high|medium|low", 
 *       "evidence": "Quote or reference the problematic part",
 *       "impact": "How this could affect business users",
 *       "user_friendly_explanation": "Clear explanation for business users",
 *       "recommended_action": "Specific action to take"
 *     }],
 *     "suggestion": "Recommendation to improve query or interpretation",
 *     "confidence": "high|medium|low"
 *   },
 *   "metadata": {
 *     "issue_count": 1,
 *     "notification_id": "conv123_1726421709"
 *   },
 *   "display_options": {
 *     "show_immediately": true,
 *     "auto_dismiss": false,
 *     "dismiss_timeout": 0,
 *     "icon": "🚨",
 *     "color": "#ff4444"
 *   }
 * }
 * 
 * CONNECTION LIFECYCLE:
 * - Connection establishes and waits for notifications (max 5 minutes)
 * - When notification delivered, server sends "connection_closing" message
 * - Connection automatically closes after 4-second grace period
 * - Client should handle reconnection if needed for subsequent queries
 */

/**
 * WebSocket Connection Manager
 * Handles connection lifecycle, authentication, and automatic reconnection
 * Updated for Response Review System with auto-close behavior
 */
class CockpitWebSocketManager {
    constructor(baseUrl, conversationId, authToken, userEmail) {
        this.baseUrl = baseUrl;
        this.conversationId = conversationId;
        this.authToken = authToken;
        this.userEmail = userEmail;
        this.socket = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectDelay = 1000; // Start with 1 second
        this.isConnecting = false;
        this.eventHandlers = new Map();
        this.pingInterval = null;
        this.connectionState = 'disconnected';
        this.notificationReceived = false;
        this.connectionTimeout = 300000; // 5 minutes max connection time
        this.connectionTimer = null;
    }

    /**
     * Establish WebSocket connection with authentication
     * Updated to handle review notification flow
     */
    async connect() {
        if (this.isConnecting || this.socket?.readyState === WebSocket.OPEN) {
            return;
        }

        this.isConnecting = true;
        this.updateConnectionState('connecting');
        this.notificationReceived = false;

        try {
            const wsUrl = `${this.baseUrl}/ws/${this.conversationId}?token=${encodeURIComponent(this.authToken)}&user_email=${encodeURIComponent(this.userEmail)}`;
            console.log('Connecting to WebSocket for response review notifications:', wsUrl);

            this.socket = new WebSocket(wsUrl);

            this.socket.onopen = this.handleOpen.bind(this);
            this.socket.onmessage = this.handleMessage.bind(this);
            this.socket.onclose = this.handleClose.bind(this);
            this.socket.onerror = this.handleError.bind(this);

        } catch (error) {
            console.error('WebSocket connection failed:', error);
            this.updateConnectionState('error');
            this.isConnecting = false;
            throw error;
        }
    }

    /**
     * Handle successful connection
     * Updated to start connection timeout timer
     */
    handleOpen(event) {
        console.log('WebSocket connected successfully - waiting for response review notifications');
        this.isConnecting = false;
        this.reconnectAttempts = 0;
        this.updateConnectionState('connected');
        this.startPingInterval();
        this.startConnectionTimer();
        this.emit('connected', { event });
    }

    /**
     * Handle incoming messages with type routing
     * Updated to handle response review notifications and connection closing
     */
    handleMessage(event) {
        try {
            const data = JSON.parse(event.data);
            console.log('WebSocket message received:', data);

            switch (data.type) {
                case 'heartbeat':
                    console.log('Heartbeat received');
                    break;

                case 'pong':
                    this.handlePong(data);
                    break;

                case 'response_quality_alert':
                    console.log('RESPONSE QUALITY ALERT:', data);
                    this.notificationReceived = true;
                    this.handleQualityAlert(data);
                    break;

                case 'connection_established':
                    console.log('Connection established:', data);
                    this.handleConnectionAck(data);
                    break;

                case 'connection_closing':
                    console.log('Server closing connection:', data.reason);
                    this.handleConnectionClosing(data);
                    break;

                case 'connection_timeout':
                    console.log('Connection timeout reached');
                    this.handleConnectionTimeout(data);
                    break;

                case 'error':
                    this.handleServerError(data);
                    break;

                default:
                    console.log('Unknown message type:', data.type);
                    this.emit('message', data);
            }
        } catch (error) {
            console.error('Error parsing WebSocket message:', error);
        }
    }

    /**
     * Handle connection close with updated reconnection logic
     * Updated to handle expected closure after notification delivery
     */
    handleClose(event) {
        console.log('WebSocket connection closed:', event.code, event.reason);
        this.updateConnectionState('disconnected');
        this.stopPingInterval();
        this.stopConnectionTimer();
        this.emit('disconnected', { event, notificationReceived: this.notificationReceived });

        // Don't auto-reconnect if notification was delivered (expected closure)
        if (this.notificationReceived || event.reason === "Notification delivered") {
            console.log('Connection closed after notification delivery - this is expected behavior');
            return;
        }

        // Attempt reconnection if not intentionally closed and no notification received
        if (event.code !== 1000 && this.reconnectAttempts < this.maxReconnectAttempts) {
            this.scheduleReconnect();
        }
    }

    /**
     * Handle connection errors
     */
    handleError(event) {
        console.error('WebSocket error:', event);
        this.updateConnectionState('error');
        this.emit('error', { event });
    }

    /**
     * Schedule automatic reconnection with exponential backoff
     */
    scheduleReconnect() {
        this.reconnectAttempts++;
        const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);

        console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts})`);

        setTimeout(() => {
            if (this.socket?.readyState !== WebSocket.OPEN) {
                this.connect().catch(error => {
                    console.error('Reconnection failed:', error);
                });
            }
        }, delay);
    }

    /**
     * Start ping interval to keep connection alive
     */
    startPingInterval() {
        this.pingInterval = setInterval(() => {
            if (this.socket?.readyState === WebSocket.OPEN) {
                this.sendPing();
            }
        }, 30000); // Ping every 30 seconds
    }

    /**
     * Stop ping interval
     */
    stopPingInterval() {
        if (this.pingInterval) {
            clearInterval(this.pingInterval);
            this.pingInterval = null;
        }
    }

    /**
     * Start connection timeout timer
     * Automatically close connection after 5 minutes if no notification received
     */
    startConnectionTimer() {
        this.connectionTimer = setTimeout(() => {
            if (this.socket?.readyState === WebSocket.OPEN && !this.notificationReceived) {
                console.log('Connection timeout reached - closing connection');
                this.socket.close(1000, 'Connection timeout');
            }
        }, this.connectionTimeout);
    }

    /**
     * Stop connection timeout timer
     */
    stopConnectionTimer() {
        if (this.connectionTimer) {
            clearTimeout(this.connectionTimer);
            this.connectionTimer = null;
        }
    }

    /**
     * Send ping message to server
     */
    sendPing() {
        const pingMessage = {
            type: 'ping',
            timestamp: new Date().toISOString()
        };
        this.sendMessage(pingMessage);
    }

    /**
     * Handle pong response from server
     */
    handlePong(data) {
        console.log('Received pong:', data.timestamp);
        this.emit('pong', data);
    }

    /**
     * Handle quality alert notifications
     * Updated to handle the comprehensive notification structure from _create_review_prompt
     */
    handleQualityAlert(data) {
        console.log('Quality alert received:', data);

        // Extract notification details
        const { priority, summary, details, metadata, display_options } = data;

        console.log(`Quality Alert [${priority.toUpperCase()}]: ${summary}`);
        console.log(`Issues found: ${details.issues.length}`);
        console.log(`Suggestion: ${details.suggestion}`);

        // Log individual issues for debugging
        details.issues.forEach((issue, index) => {
            console.log(`Issue ${index + 1} [${issue.severity}]:`, {
                type: issue.type,
                description: issue.description,
                evidence: issue.evidence,
                impact: issue.impact,
                action: issue.recommended_action
            });
        });

        this.emit('qualityAlert', data);
    }

    /**
     * Handle connection closing notification
     * Server warns before closing connection after notification delivery
     */
    handleConnectionClosing(data) {
        console.log('Server is closing connection:', data);
        this.emit('connectionClosing', data);

        // Connection will close in a few seconds, prepare for cleanup
        // Don't attempt reconnection as this is expected behavior
    }

    /**
     * Handle connection timeout notification
     * Server notifies before closing due to timeout
     */
    handleConnectionTimeout(data) {
        console.log('Connection timeout reached:', data);
        this.emit('connectionTimeout', data);
    }

    /**
     * Handle connection acknowledgment
     */
    handleConnectionAck(data) {
        console.log('Connection acknowledged:', data);
        this.emit('connectionAck', data);
    }

    /**
     * Handle server error messages
     */
    handleServerError(data) {
        console.error('Server error:', data);
        this.emit('serverError', data);
    }

    /**
     * Send message to server
     */
    sendMessage(message) {
        if (this.socket?.readyState === WebSocket.OPEN) {
            this.socket.send(JSON.stringify(message));
        } else {
            console.warn('Cannot send message: WebSocket not connected');
        }
    }

    /**
     * Update connection state and notify listeners
     */
    updateConnectionState(newState) {
        const oldState = this.connectionState;
        this.connectionState = newState;
        this.emit('stateChanged', { oldState, newState });
    }

    /**
     * Register event handler
     */
    on(event, handler) {
        if (!this.eventHandlers.has(event)) {
            this.eventHandlers.set(event, []);
        }
        this.eventHandlers.get(event).push(handler);
    }

    /**
     * Remove event handler
     */
    off(event, handler) {
        if (this.eventHandlers.has(event)) {
            const handlers = this.eventHandlers.get(event);
            const index = handlers.indexOf(handler);
            if (index > -1) {
                handlers.splice(index, 1);
            }
        }
    }

    /**
     * Emit event to registered handlers
     */
    emit(event, data) {
        if (this.eventHandlers.has(event)) {
            this.eventHandlers.get(event).forEach(handler => {
                try {
                    handler(data);
                } catch (error) {
                    console.error(`Error in ${event} handler:`, error);
                }
            });
        }
    }

    /**
     * Manually disconnect WebSocket
     */
    disconnect() {
        this.stopPingInterval();
        if (this.socket) {
            this.socket.close(1000, 'Client disconnect');
            this.socket = null;
        }
        this.updateConnectionState('disconnected');
    }

    /**
     * Get current connection status
     */
    getConnectionStatus() {
        return {
            state: this.connectionState,
            readyState: this.socket?.readyState,
            reconnectAttempts: this.reconnectAttempts,
            conversationId: this.conversationId
        };
    }
}

/**
 * Notification Manager
 * Handles display and management of quality alert notifications
 */
class NotificationManager {
    constructor(containerId = 'notification-container') {
        this.container = document.getElementById(containerId) || this.createContainer();
        this.notifications = new Map();
        this.defaultTimeouts = {
            low: 5000,
            medium: 8000,
            high: 0, // Manual dismiss only
            critical: 0 // Manual dismiss only
        };
    }

    /**
     * Create notification container if it doesn't exist
     */
    createContainer() {
        const container = document.createElement('div');
        container.id = 'notification-container';
        container.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            z-index: 10000;
            max-width: 400px;
        `;
        document.body.appendChild(container);
        return container;
    }

    /**
     * Display quality alert notification
     * Updated to handle the comprehensive notification structure from response review system
     */
    displayQualityAlert(alertData) {
        const notificationId = alertData.metadata?.notification_id || `alert-${Date.now()}`;
        const notification = this.createNotificationElement(alertData, notificationId);

        this.container.appendChild(notification);
        this.notifications.set(notificationId, notification);

        // Use server-provided display options
        const timeout = alertData.display_options?.dismiss_timeout || this.defaultTimeouts[alertData.priority] || 5000;
        if (timeout > 0 && alertData.display_options?.auto_dismiss !== false) {
            setTimeout(() => {
                this.dismissNotification(notificationId);
            }, timeout);
        }

        // Add entrance animation
        setTimeout(() => {
            notification.classList.add('show');
        }, 10);

        return notificationId;
    }

    /**
     * Create notification DOM element
     */
    createNotificationElement(alertData, notificationId) {
        const notification = document.createElement('div');
        notification.className = `notification priority-${alertData.priority}`;
        notification.id = notificationId;

        // Apply styles based on priority
        const styles = this.getNotificationStyles(alertData.priority);
        notification.style.cssText = styles;

        // Create notification content
        const content = this.createNotificationContent(alertData);
        notification.innerHTML = content;

        // Add dismiss button functionality
        const dismissBtn = notification.querySelector('.dismiss-btn');
        if (dismissBtn) {
            dismissBtn.onclick = () => this.dismissNotification(notificationId);
        }

        // Add click handlers for actions
        const actionBtns = notification.querySelectorAll('.action-btn');
        actionBtns.forEach(btn => {
            btn.onclick = (e) => {
                e.stopPropagation();
                this.handleNotificationAction(btn.dataset.action, alertData);
            };
        });

        return notification;
    }

    /**
     * Get notification styles based on priority
     * Updated to use server-provided display options
     */
    getNotificationStyles(alertData) {
        const priority = alertData.priority;
        const displayOptions = alertData.display_options || {};

        const baseStyles = `
            margin-bottom: 10px;
            padding: 16px;
            border-radius: 8px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
            font-size: 14px;
            line-height: 1.4;
            max-width: 100%;
            opacity: 0;
            transform: translateX(100%);
            transition: all 0.3s ease-in-out;
            position: relative;
        `;

        // Use server-provided color or fallback to priority-based colors
        const customColor = displayOptions.color;
        const priorityStyles = {
            low: customColor || '#f0f9ff; border-left: 4px solid #0ea5e9; color: #0c4a6e;',
            medium: customColor || '#fefce8; border-left: 4px solid #eab308; color: #713f12;',
            high: customColor || '#fff1f2; border-left: 4px solid #ef4444; color: #7f1d1d;',
            critical: customColor || '#7c2d12; border-left: 4px solid #dc2626; color: white; font-weight: 600;'
        };

        const colorStyle = customColor ?
            `background: ${customColor}; border-left: 4px solid ${customColor}; color: white;` :
            priorityStyles[priority];

        return `${baseStyles} background: ${colorStyle}`;
    }

    /**
     * Create notification content HTML
     * Updated to handle the detailed issue structure from response review system
     */
    createNotificationContent(alertData) {
        const icon = alertData.display_options?.icon || this.getNotificationIcon(alertData.priority);
        const title = this.getNotificationTitle(alertData);
        const message = this.formatNotificationMessage(alertData);
        const issuesHtml = this.formatIssuesHtml(alertData.details?.issues || []);

        return `
            <div style="display: flex; align-items: flex-start;">
                <div style="margin-right: 12px; font-size: 18px;">
                    ${icon}
                </div>
                <div style="flex: 1;">
                    <div style="font-weight: 600; margin-bottom: 4px;">
                        ${title}
                    </div>
                    <div style="margin-bottom: 8px;">
                        ${message}
                    </div>
                    ${issuesHtml}
                    ${this.createSuggestionHtml(alertData.details?.suggestion)}
                </div>
                <button class="dismiss-btn" style="
                    background: none;
                    border: none;
                    font-size: 18px;
                    cursor: pointer;
                    opacity: 0.6;
                    padding: 0;
                    margin-left: 8px;
                ">&times;</button>
            </div>
        `;
    }

    /**
     * Format issues HTML for detailed display
     */
    formatIssuesHtml(issues) {
        if (!issues || issues.length === 0) return '';

        const issuesHtml = issues.map(issue => `
            <div style="margin: 8px 0; padding: 8px; background: rgba(0,0,0,0.05); border-radius: 4px;">
                <div style="font-weight: 500; margin-bottom: 2px;">
                    ${issue.title || this.getIssueTitle(issue.type)} 
                    <span style="font-size: 12px; opacity: 0.7;">[${issue.severity}]</span>
                </div>
                <div style="font-size: 13px; margin-bottom: 4px;">
                    ${issue.user_friendly_explanation || issue.description}
                </div>
                ${issue.recommended_action ? `
                    <div style="font-size: 12px; font-style: italic; color: #666;">
                        💡 ${issue.recommended_action}
                    </div>
                ` : ''}
            </div>
        `).join('');

        return `
            <div style="margin-top: 8px;">
                <div style="font-weight: 500; margin-bottom: 4px;">Issues Detected:</div>
                ${issuesHtml}
            </div>
        `;
    }

    /**
     * Create suggestion HTML
     */
    createSuggestionHtml(suggestion) {
        if (!suggestion) return '';

        return `
            <div style="margin-top: 8px; padding: 8px; background: rgba(0,0,0,0.08); border-radius: 4px; border-left: 3px solid #2563eb;">
                <div style="font-weight: 500; margin-bottom: 2px;">💡 Suggestion:</div>
                <div style="font-size: 13px;">${suggestion}</div>
            </div>
        `;
    }

    /**
     * Get issue title from issue type
     */
    getIssueTitle(issueType) {
        const titles = {
            'factual_inconsistency': 'Data Accuracy Issue',
            'logical_error': 'Logic Problem',
            'missing_information': 'Incomplete Information',
            'query_misinterpretation': 'Query Understanding Issue',
            'unclear_explanation': 'Clarity Issue'
        };
        return titles[issueType] || 'Quality Issue';
    }

    /**
     * Get icon for notification priority
     */
    getNotificationIcon(priority) {
        const icons = {
            low: '💡',
            medium: '⚠️',
            high: '🚨',
            critical: '🔥'
        };
        return icons[priority] || '💡';
    }

    /**
     * Get notification title based on alert data
     */
    getNotificationTitle(alertData) {
        const titles = {
            quality_issues_detected: 'Quality Issues Detected',
            data_accuracy_concern: 'Data Accuracy Concern',
            response_incomplete: 'Incomplete Response',
            formatting_issues: 'Formatting Issues'
        };
        return titles[alertData.subtype] || 'Response Quality Alert';
    }

    /**
     * Format notification message
     */
    formatNotificationMessage(alertData) {
        let message = alertData.data?.summary || 'Response quality issues have been detected.';

        if (alertData.data?.issues?.length > 0) {
            const issueCount = alertData.data.issues.length;
            message += ` (${issueCount} issue${issueCount > 1 ? 's' : ''} found)`;
        }

        return message;
    }

    /**
     * Create notification action buttons
     */
    createNotificationActions(alertData) {
        if (!alertData.data?.suggested_actions?.length) {
            return '';
        }

        const actions = alertData.data.suggested_actions.map(action =>
            `<button class="action-btn" data-action="${action}" style="
                background: rgba(0, 0, 0, 0.1);
                border: 1px solid rgba(0, 0, 0, 0.2);
                border-radius: 4px;
                padding: 4px 8px;
                margin-right: 8px;
                margin-top: 8px;
                cursor: pointer;
                font-size: 12px;
            ">${this.formatActionText(action)}</button>`
        ).join('');

        return `<div>${actions}</div>`;
    }

    /**
     * Format action button text
     */
    formatActionText(action) {
        return action.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
    }

    /**
     * Handle notification action button clicks
     */
    handleNotificationAction(action, alertData) {
        console.log('Notification action clicked:', action, alertData);

        // Emit custom event for application to handle
        const event = new CustomEvent('notificationAction', {
            detail: { action, alertData }
        });
        document.dispatchEvent(event);
    }

    /**
     * Dismiss notification with animation
     */
    dismissNotification(notificationId) {
        const notification = this.notifications.get(notificationId);
        if (notification) {
            notification.style.transform = 'translateX(100%)';
            notification.style.opacity = '0';

            setTimeout(() => {
                if (notification.parentNode) {
                    notification.parentNode.removeChild(notification);
                }
                this.notifications.delete(notificationId);
            }, 300);
        }
    }

    /**
     * Clear all notifications
     */
    clearAll() {
        this.notifications.forEach((notification, id) => {
            this.dismissNotification(id);
        });
    }
}

// Add show class styles to document head
const styleSheet = document.createElement('style');
styleSheet.textContent = `
    .notification.show {
        opacity: 1 !important;
        transform: translateX(0) !important;
    }
    
    .notification .dismiss-btn:hover {
        opacity: 1 !important;
    }
    
    .notification .action-btn:hover {
        background: rgba(0, 0, 0, 0.2) !important;
    }
`;
document.head.appendChild(styleSheet);

/**
 * Complete Integration Example
 * Demonstrates full implementation with query execution and notification handling
 */
class CockpitClient {
    constructor(config) {
        this.config = config;
        this.wsManager = null;
        this.notificationManager = new NotificationManager();
        this.setupEventHandlers();
    }

    /**
     * Initialize WebSocket connection and notification handling
     */
    async initialize(conversationId) {
        // Create WebSocket manager
        this.wsManager = new CockpitWebSocketManager(
            this.config.wsBaseUrl,
            conversationId,
            this.config.authToken,
            this.config.userEmail
        );

        // Set up event handlers
        this.wsManager.on('qualityAlert', (data) => {
            this.notificationManager.displayQualityAlert(data);
        });

        this.wsManager.on('connected', () => {
            console.log('Successfully connected to Cockpit service');
            this.updateConnectionStatus('connected');
        });

        this.wsManager.on('disconnected', () => {
            console.log('Disconnected from Cockpit service');
            this.updateConnectionStatus('disconnected');
        });

        this.wsManager.on('error', (data) => {
            console.error('WebSocket error:', data);
            this.updateConnectionStatus('error');
        });

        // Connect to WebSocket
        await this.wsManager.connect();
    }

    /**
     * Execute query with automatic WebSocket setup
     */
    async executeQuery(query, conversationId) {
        // Ensure WebSocket connection is established
        if (!this.wsManager || this.wsManager.connectionState !== 'connected') {
            await this.initialize(conversationId);
        }

        // Execute query via REST API
        const response = await fetch(`${this.config.apiBaseUrl}/api/v2/execute_query`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Authorization-Token': this.config.authToken,
                'X-User-Email': this.config.userEmail
            },
            body: JSON.stringify({
                conversation_id: conversationId,
                query: query
            })
        });

        if (!response.ok) {
            throw new Error(`Query execution failed: ${response.statusText}`);
        }

        return await response.json();
    }

    /**
     * Set up global event handlers
     */
    setupEventHandlers() {
        // Handle notification actions
        document.addEventListener('notificationAction', (event) => {
            const { action, alertData } = event.detail;
            this.handleNotificationAction(action, alertData);
        });

        // Handle page visibility changes
        document.addEventListener('visibilitychange', () => {
            if (document.hidden) {
                // Page is hidden, may want to reduce ping frequency
                console.log('Page hidden - WebSocket remains active');
            } else {
                // Page is visible, ensure connection is active
                if (this.wsManager && this.wsManager.connectionState !== 'connected') {
                    this.wsManager.connect();
                }
            }
        });
    }

    /**
     * Handle notification action clicks
     */
    handleNotificationAction(action, alertData) {
        switch (action) {
            case 'regenerate_response':
                this.regenerateResponse(alertData.conversation_id);
                break;
            case 'modify_query':
                this.showQueryModificationDialog(alertData);
                break;
            case 'view_details':
                this.showIssueDetails(alertData);
                break;
            default:
                console.log('Unhandled notification action:', action);
        }
    }

    /**
     * Update connection status in UI
     */
    updateConnectionStatus(status) {
        const statusElement = document.getElementById('connection-status');
        if (statusElement) {
            statusElement.textContent = status;
            statusElement.className = `status ${status}`;
        }
    }

    /**
     * Clean up resources
     */
    destroy() {
        if (this.wsManager) {
            this.wsManager.disconnect();
        }
        this.notificationManager.clearAll();
    }
}

// Export for module use
if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
        CockpitWebSocketManager,
        NotificationManager,
        CockpitClient
    };
}

