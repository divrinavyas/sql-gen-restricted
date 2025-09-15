# Frontend WebSocket Integration Guide
## Real-time Response Quality Notifications for UI/UX Designers

### 🎯 **Overview**
This guide helps frontend designers and developers integrate real-time quality notifications from the PEP FPA Cockpit GenAI service. When users submit queries, an AI system analyzes responses in the background and sends instant notifications if quality issues are detected.

---

## 🚀 **Quick Start for Designers**

### **What You're Building**
A notification system that alerts users when their AI-generated responses might have quality issues, allowing them to take immediate corrective action.

### **User Flow**
1. **User submits query** → Response appears immediately
2. **Background AI analysis** → Quality check happens behind the scenes  
3. **Issue detection** → Real-time notification appears
4. **User action** → Options to regenerate, modify, or dismiss

---

## 🔧 **Technical Implementation**

### **Step 1: Include the WebSocket Manager**
```html
<!-- Include the WebSocket client library -->
<script src="path/to/client_examples.js"></script>
```

### **Step 2: Initialize Connection**
```javascript
// Initialize the WebSocket manager
const wsManager = new CockpitWebSocketManager(
    'ws://your-api-domain.com',    // WebSocket server URL
    'conversation-123',             // Unique conversation ID
    'your-auth-token',             // Authentication token
    'user@company.com'             // User email
);

// Set up notification handler
wsManager.on('qualityAlert', handleQualityNotification);

// Connect to start receiving notifications
await wsManager.connect();
```

### **Step 3: Handle Quality Notifications**
```javascript
function handleQualityNotification(alertData) {
    // alertData contains detailed quality issue information
    displayQualityAlert(alertData);
}
```

---

## 📋 **Notification Data Structure**

When quality issues are detected, you'll receive a notification with this structure:

```javascript
{
    type: "response_quality_alert",
    priority: "high",  // low, medium, high, critical
    summary: "Issues detected in your response analysis",
    conversation_id: "conversation-123",
    timestamp: "2025-09-15T17:35:09.123Z",
    
    details: {
        issues: [
            {
                id: "issue_1",
                type: "factual_inconsistency",  // Issue category
                title: "Data Accuracy Issue",
                description: "Specific issue description", 
                severity: "high",  // low, medium, high
                evidence: "Quote showing the problem",
                impact: "How this affects business users",
                user_friendly_explanation: "Clear explanation for users",
                recommended_action: "Specific action to take"
            }
        ],
        suggestion: "Overall recommendation to improve quality",
        confidence: "high"  // How confident the AI is about these issues
    },
    
    display_options: {
        show_immediately: true,
        auto_dismiss: false,
        icon: "🚨",
        color: "#ff4444"
    }
}
```

---

## 🎨 **UI/UX Design Patterns**

### **1. Toast Notification (Recommended)**
```javascript
function displayQualityAlert(alertData) {
    const notification = document.createElement('div');
    notification.className = `quality-notification priority-${alertData.priority}`;
    
    notification.innerHTML = `
        <div class="notification-content">
            <div class="notification-header">
                <span class="icon">${alertData.display_options.icon}</span>
                <h4>Response Quality Alert</h4>
                <button class="close-btn" onclick="dismissNotification(this)">×</button>
            </div>
            
            <div class="notification-body">
                <p class="summary">${alertData.summary}</p>
                
                <div class="issues-list">
                    ${alertData.details.issues.map(issue => `
                        <div class="issue-item">
                            <div class="issue-title">
                                ${issue.title} 
                                <span class="severity-badge ${issue.severity}">${issue.severity}</span>
                            </div>
                            <p class="issue-description">${issue.user_friendly_explanation}</p>
                            ${issue.recommended_action ? `
                                <div class="recommended-action">
                                    💡 ${issue.recommended_action}
                                </div>
                            ` : ''}
                        </div>
                    `).join('')}
                </div>
                
                ${alertData.details.suggestion ? `
                    <div class="suggestion">
                        <strong>💡 Suggestion:</strong> ${alertData.details.suggestion}
                    </div>
                ` : ''}
            </div>
            
            <div class="notification-actions">
                <button class="action-btn primary" onclick="regenerateResponse('${alertData.conversation_id}')">
                    🔄 Regenerate Response
                </button>
                <button class="action-btn secondary" onclick="modifyQuery('${alertData.conversation_id}')">
                    ✏️ Modify Query
                </button>
                <button class="action-btn tertiary" onclick="viewDetails('${alertData.conversation_id}')">
                    📋 View Details
                </button>
            </div>
        </div>
    `;
    
    // Add to notification container
    document.getElementById('notification-container').appendChild(notification);
    
    // Animate in
    setTimeout(() => notification.classList.add('show'), 100);
}
```

### **2. Inline Response Warning**
```javascript
function addResponseWarning(alertData) {
    const responseElement = document.querySelector(`[data-conversation="${alertData.conversation_id}"]`);
    
    if (responseElement) {
        const warningBanner = document.createElement('div');
        warningBanner.className = 'response-warning';
        warningBanner.innerHTML = `
            <div class="warning-content">
                <span class="warning-icon">⚠️</span>
                <span class="warning-text">
                    Quality issues detected - ${alertData.details.issues.length} issue(s) found
                </span>
                <button class="details-btn" onclick="showIssueDetails('${alertData.conversation_id}')">
                    View Details
                </button>
            </div>
        `;
        
        // Insert warning above the response
        responseElement.insertBefore(warningBanner, responseElement.firstChild);
    }
}
```

### **3. Modal Dialog for Detailed Issues**
```javascript
function showDetailedIssues(alertData) {
    const modal = document.createElement('div');
    modal.className = 'quality-issues-modal';
    modal.innerHTML = `
        <div class="modal-overlay" onclick="closeModal(this)"></div>
        <div class="modal-content">
            <div class="modal-header">
                <h3>Response Quality Analysis</h3>
                <button class="close-modal" onclick="closeModal(this)">×</button>
            </div>
            
            <div class="modal-body">
                <div class="analysis-summary">
                    <div class="summary-item">
                        <label>Issues Found:</label>
                        <span class="count">${alertData.details.issues.length}</span>
                    </div>
                    <div class="summary-item">
                        <label>Confidence Level:</label>
                        <span class="confidence ${alertData.details.confidence}">
                            ${alertData.details.confidence}
                        </span>
                    </div>
                </div>
                
                <div class="issues-detailed">
                    ${alertData.details.issues.map((issue, index) => `
                        <div class="issue-card">
                            <div class="issue-header">
                                <h4>Issue ${index + 1}: ${issue.title}</h4>
                                <span class="severity-indicator ${issue.severity}">
                                    ${issue.severity}
                                </span>
                            </div>
                            
                            <div class="issue-content">
                                <div class="description">
                                    <h5>Description:</h5>
                                    <p>${issue.user_friendly_explanation}</p>
                                </div>
                                
                                ${issue.evidence ? `
                                    <div class="evidence">
                                        <h5>Evidence:</h5>
                                        <blockquote>${issue.evidence}</blockquote>
                                    </div>
                                ` : ''}
                                
                                ${issue.impact ? `
                                    <div class="impact">
                                        <h5>Business Impact:</h5>
                                        <p>${issue.impact}</p>
                                    </div>
                                ` : ''}
                                
                                ${issue.recommended_action ? `
                                    <div class="action">
                                        <h5>Recommended Action:</h5>
                                        <p>${issue.recommended_action}</p>
                                    </div>
                                ` : ''}
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
            
            <div class="modal-footer">
                <button class="btn-primary" onclick="regenerateWithFixes('${alertData.conversation_id}')">
                    Regenerate with Fixes
                </button>
                <button class="btn-secondary" onclick="exportAnalysis('${alertData.conversation_id}')">
                    Export Analysis
                </button>
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    setTimeout(() => modal.classList.add('show'), 100);
}
```

---

## 🎨 **CSS Styling Examples**

### **Notification Toast Styles**
```css
.quality-notification {
    position: fixed;
    top: 20px;
    right: 20px;
    max-width: 400px;
    background: white;
    border-radius: 12px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.12);
    border-left: 4px solid #ff4444;
    opacity: 0;
    transform: translateX(100%);
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    z-index: 10000;
}

.quality-notification.show {
    opacity: 1;
    transform: translateX(0);
}

.quality-notification.priority-low {
    border-left-color: #3b82f6;
}

.quality-notification.priority-medium {
    border-left-color: #f59e0b;
}

.quality-notification.priority-high {
    border-left-color: #ef4444;
}

.quality-notification.priority-critical {
    border-left-color: #dc2626;
    background: #fef2f2;
}

.notification-header {
    display: flex;
    align-items: center;
    padding: 16px 16px 8px;
    gap: 8px;
}

.notification-header .icon {
    font-size: 20px;
}

.notification-header h4 {
    flex: 1;
    margin: 0;
    font-size: 16px;
    font-weight: 600;
    color: #1f2937;
}

.close-btn {
    background: none;
    border: none;
    font-size: 18px;
    cursor: pointer;
    opacity: 0.6;
    transition: opacity 0.2s;
}

.close-btn:hover {
    opacity: 1;
}

.notification-body {
    padding: 0 16px 8px;
}

.summary {
    margin: 0 0 12px;
    color: #4b5563;
    font-size: 14px;
}

.issues-list {
    margin-bottom: 12px;
}

.issue-item {
    margin-bottom: 8px;
    padding: 8px;
    background: #f9fafb;
    border-radius: 6px;
}

.issue-title {
    display: flex;
    align-items: center;
    gap: 8px;
    font-weight: 500;
    margin-bottom: 4px;
}

.severity-badge {
    padding: 2px 6px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 500;
    text-transform: uppercase;
}

.severity-badge.low {
    background: #dbeafe;
    color: #1e40af;
}

.severity-badge.medium {
    background: #fef3c7;
    color: #92400e;
}

.severity-badge.high {
    background: #fee2e2;
    color: #991b1b;
}

.issue-description {
    margin: 0;
    font-size: 13px;
    color: #6b7280;
}

.recommended-action {
    margin-top: 4px;
    font-size: 12px;
    color: #059669;
    font-style: italic;
}

.suggestion {
    padding: 8px;
    background: #eff6ff;
    border-radius: 6px;
    border-left: 3px solid #3b82f6;
    font-size: 13px;
    color: #1e40af;
}

.notification-actions {
    display: flex;
    gap: 8px;
    padding: 8px 16px 16px;
    flex-wrap: wrap;
}

.action-btn {
    padding: 6px 12px;
    border-radius: 6px;
    border: none;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.2s;
}

.action-btn.primary {
    background: #3b82f6;
    color: white;
}

.action-btn.primary:hover {
    background: #2563eb;
}

.action-btn.secondary {
    background: #f3f4f6;
    color: #374151;
}

.action-btn.secondary:hover {
    background: #e5e7eb;
}

.action-btn.tertiary {
    background: transparent;
    color: #6b7280;
    border: 1px solid #d1d5db;
}

.action-btn.tertiary:hover {
    background: #f9fafb;
}
```

### **Response Warning Styles**
```css
.response-warning {
    background: linear-gradient(90deg, #fef3c7 0%, #fbbf24 100%);
    border: 1px solid #f59e0b;
    border-radius: 8px;
    padding: 12px;
    margin-bottom: 12px;
    display: flex;
    align-items: center;
    gap: 8px;
    animation: slideIn 0.3s ease-out;
}

@keyframes slideIn {
    from {
        opacity: 0;
        transform: translateY(-10px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.warning-icon {
    font-size: 18px;
    flex-shrink: 0;
}

.warning-text {
    flex: 1;
    font-weight: 500;
    color: #92400e;
}

.details-btn {
    background: #f59e0b;
    color: white;
    border: none;
    padding: 6px 12px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: 500;
    cursor: pointer;
    transition: background 0.2s;
}

.details-btn:hover {
    background: #d97706;
}
```

---

## ⚙️ **Action Handlers**

### **Regenerate Response**
```javascript
async function regenerateResponse(conversationId) {
    try {
        // Show loading state
        showLoadingState('Regenerating response...');
        
        // Call API to regenerate
        const response = await fetch('/api/v2/execute_query', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Authorization-Token': getAuthToken(),
                'X-User-Email': getUserEmail()
            },
            body: JSON.stringify({
                conversation_id: conversationId,
                regenerate: true
            })
        });
        
        const result = await response.json();
        
        // Update UI with new response
        updateResponseInChat(conversationId, result);
        
        // Hide any existing quality warnings
        clearQualityWarnings(conversationId);
        
        showSuccessMessage('Response regenerated successfully');
        
    } catch (error) {
        showErrorMessage('Failed to regenerate response: ' + error.message);
    } finally {
        hideLoadingState();
    }
}
```

### **Modify Query**
```javascript
function modifyQuery(conversationId) {
    // Get the original query
    const originalQuery = getOriginalQuery(conversationId);
    
    // Show query modification modal
    const modal = createQueryModificationModal(originalQuery, conversationId);
    document.body.appendChild(modal);
    
    // Focus on the query input
    const queryInput = modal.querySelector('.query-input');
    queryInput.focus();
    queryInput.select();
}

function createQueryModificationModal(originalQuery, conversationId) {
    const modal = document.createElement('div');
    modal.className = 'query-modification-modal';
    modal.innerHTML = `
        <div class="modal-overlay" onclick="closeModal(this)"></div>
        <div class="modal-content">
            <div class="modal-header">
                <h3>Modify Your Query</h3>
                <button class="close-modal" onclick="closeModal(this)">×</button>
            </div>
            
            <div class="modal-body">
                <label for="modified-query">Refine your question for better results:</label>
                <textarea 
                    id="modified-query" 
                    class="query-input" 
                    rows="3"
                    placeholder="Enter your modified query..."
                >${originalQuery}</textarea>
                
                <div class="query-suggestions">
                    <h4>💡 Suggestions for better results:</h4>
                    <ul>
                        <li>Be more specific about the data you need</li>
                        <li>Include time periods (e.g., "last quarter", "2023")</li>
                        <li>Specify metrics or dimensions clearly</li>
                        <li>Ask for comparisons if relevant</li>
                    </ul>
                </div>
            </div>
            
            <div class="modal-footer">
                <button class="btn-primary" onclick="submitModifiedQuery('${conversationId}')">
                    Execute Modified Query
                </button>
                <button class="btn-secondary" onclick="closeModal(this)">
                    Cancel
                </button>
            </div>
        </div>
    `;
    
    return modal;
}

async function submitModifiedQuery(conversationId) {
    const modifiedQuery = document.getElementById('modified-query').value.trim();
    
    if (!modifiedQuery) {
        showErrorMessage('Please enter a modified query');
        return;
    }
    
    try {
        // Close modal
        closeModal(document.querySelector('.query-modification-modal'));
        
        // Show loading state
        showLoadingState('Executing modified query...');
        
        // Execute new query
        const response = await fetch('/api/v2/execute_query', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-Authorization-Token': getAuthToken(),
                'X-User-Email': getUserEmail()
            },
            body: JSON.stringify({
                conversation_id: conversationId,
                query: modifiedQuery
            })
        });
        
        const result = await response.json();
        
        // Update UI with new response
        updateResponseInChat(conversationId, result);
        
        // Clear any existing quality warnings
        clearQualityWarnings(conversationId);
        
        showSuccessMessage('Modified query executed successfully');
        
    } catch (error) {
        showErrorMessage('Failed to execute modified query: ' + error.message);
    } finally {
        hideLoadingState();
    }
}
```

---

## 🔄 **Connection Lifecycle Management**

### **Automatic Connection Handling**
```javascript
class QualityNotificationManager {
    constructor(apiConfig) {
        this.apiConfig = apiConfig;
        this.wsManager = null;
        this.activeConnections = new Map();
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 3;
    }
    
    // Initialize for a new conversation
    async initializeForConversation(conversationId) {
        // Clean up any existing connection
        if (this.wsManager) {
            this.wsManager.disconnect();
        }
        
        // Create new WebSocket manager
        this.wsManager = new CockpitWebSocketManager(
            this.apiConfig.wsBaseUrl,
            conversationId,
            this.apiConfig.authToken,
            this.apiConfig.userEmail
        );
        
        // Set up event handlers
        this.setupEventHandlers();
        
        // Connect
        await this.wsManager.connect();
        
        // Track this connection
        this.activeConnections.set(conversationId, this.wsManager);
        
        console.log(`WebSocket initialized for conversation: ${conversationId}`);
    }
    
    setupEventHandlers() {
        // Handle quality alerts
        this.wsManager.on('qualityAlert', (alertData) => {
            this.handleQualityAlert(alertData);
        });
        
        // Handle connection closing (expected after notification)
        this.wsManager.on('connectionClosing', (data) => {
            console.log('Connection closing after notification delivery:', data);
            // This is expected behavior - don't reconnect
        });
        
        // Handle unexpected disconnections
        this.wsManager.on('disconnected', ({ event, notificationReceived }) => {
            if (!notificationReceived && event.code !== 1000) {
                console.log('Unexpected disconnection, attempting reconnect...');
                this.attemptReconnect();
            }
        });
        
        // Handle connection errors
        this.wsManager.on('error', (errorData) => {
            console.error('WebSocket error:', errorData);
            this.showConnectionError();
        });
    }
    
    handleQualityAlert(alertData) {
        // Display notification to user
        this.displayQualityNotification(alertData);
        
        // Log for analytics
        this.logQualityEvent(alertData);
        
        // Update UI state
        this.updateUIForQualityIssues(alertData);
    }
    
    async attemptReconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            this.showReconnectionFailed();
            return;
        }
        
        this.reconnectAttempts++;
        const delay = Math.pow(2, this.reconnectAttempts) * 1000; // Exponential backoff
        
        console.log(`Reconnection attempt ${this.reconnectAttempts} in ${delay}ms`);
        
        setTimeout(async () => {
            try {
                await this.wsManager.connect();
                this.reconnectAttempts = 0; // Reset on successful connection
                console.log('Reconnection successful');
            } catch (error) {
                console.error('Reconnection failed:', error);
                this.attemptReconnect();
            }
        }, delay);
    }
    
    // Clean up when conversation ends
    cleanupConnection(conversationId) {
        const connection = this.activeConnections.get(conversationId);
        if (connection) {
            connection.disconnect();
            this.activeConnections.delete(conversationId);
        }
    }
    
    // Clean up all connections
    cleanup() {
        this.activeConnections.forEach((connection, conversationId) => {
            connection.disconnect();
        });
        this.activeConnections.clear();
        
        if (this.wsManager) {
            this.wsManager.disconnect();
            this.wsManager = null;
        }
    }
}
```

---

## 📱 **Responsive Design Considerations**

### **Mobile-Optimized Notifications**
```css
@media (max-width: 768px) {
    .quality-notification {
        position: fixed;
        top: auto;
        bottom: 20px;
        left: 20px;
        right: 20px;
        max-width: none;
        transform: translateY(100%);
    }
    
    .quality-notification.show {
        transform: translateY(0);
    }
    
    .notification-actions {
        flex-direction: column;
    }
    
    .action-btn {
        width: 100%;
        padding: 12px;
        font-size: 14px;
    }
}

@media (max-width: 480px) {
    .quality-issues-modal .modal-content {
        margin: 10px;
        max-height: calc(100vh - 20px);
        overflow-y: auto;
    }
    
    .issue-card {
        margin-bottom: 16px;
    }
    
    .modal-footer {
        flex-direction: column;
        gap: 8px;
    }
    
    .modal-footer button {
        width: 100%;
    }
}
```

---

## ✨ **Advanced Features**

### **Notification Persistence**
```javascript
class NotificationPersistence {
    constructor() {
        this.storageKey = 'cockpit_quality_notifications';
    }
    
    // Save notification for later viewing
    saveNotification(alertData) {
        const notifications = this.getStoredNotifications();
        notifications.unshift({
            ...alertData,
            saved_at: new Date().toISOString(),
            id: this.generateNotificationId(alertData)
        });
        
        // Keep only last 50 notifications
        const trimmed = notifications.slice(0, 50);
        localStorage.setItem(this.storageKey, JSON.stringify(trimmed));
    }
    
    // Get all stored notifications
    getStoredNotifications() {
        try {
            const stored = localStorage.getItem(this.storageKey);
            return stored ? JSON.parse(stored) : [];
        } catch (error) {
            console.error('Error loading stored notifications:', error);
            return [];
        }
    }
    
    // Show notification history
    showNotificationHistory() {
        const notifications = this.getStoredNotifications();
        const modal = this.createHistoryModal(notifications);
        document.body.appendChild(modal);
    }
    
    createHistoryModal(notifications) {
        const modal = document.createElement('div');
        modal.className = 'notification-history-modal';
        modal.innerHTML = `
            <div class="modal-overlay" onclick="closeModal(this)"></div>
            <div class="modal-content">
                <div class="modal-header">
                    <h3>Quality Notification History</h3>
                    <button class="close-modal" onclick="closeModal(this)">×</button>
                </div>
                
                <div class="modal-body">
                    ${notifications.length === 0 ? `
                        <div class="empty-state">
                            <p>No quality notifications yet.</p>
                        </div>
                    ` : `
                        <div class="notifications-list">
                            ${notifications.map(notification => this.createHistoryItem(notification)).join('')}
                        </div>
                    `}
                </div>
            </div>
        `;
        
        return modal;
    }
    
    createHistoryItem(notification) {
        const timeAgo = this.getTimeAgo(notification.saved_at);
        return `
            <div class="history-item priority-${notification.priority}">
                <div class="history-header">
                    <span class="priority-badge ${notification.priority}">
                        ${notification.priority}
                    </span>
                    <span class="timestamp">${timeAgo}</span>
                </div>
                <div class="history-content">
                    <h4>${notification.summary}</h4>
                    <p>Conversation: ${notification.conversation_id}</p>
                    <p>Issues: ${notification.details.issues.length}</p>
                </div>
                <div class="history-actions">
                    <button onclick="viewHistoryDetails('${notification.id}')">
                        View Details
                    </button>
                </div>
            </div>
        `;
    }
    
    getTimeAgo(timestamp) {
        const now = new Date();
        const time = new Date(timestamp);
        const diffMs = now - time;
        const diffMins = Math.floor(diffMs / 60000);
        const diffHours = Math.floor(diffMins / 60);
        const diffDays = Math.floor(diffHours / 24);
        
        if (diffMins < 1) return 'Just now';
        if (diffMins < 60) return `${diffMins}m ago`;
        if (diffHours < 24) return `${diffHours}h ago`;
        return `${diffDays}d ago`;
    }
    
    generateNotificationId(alertData) {
        return `${alertData.conversation_id}_${Date.now()}`;
    }
}
```

### **Analytics Integration**
```javascript
class QualityAnalytics {
    constructor(analyticsConfig) {
        this.config = analyticsConfig;
    }
    
    // Track quality notification events
    trackQualityEvent(eventType, alertData) {
        const eventData = {
            event_type: eventType,
            conversation_id: alertData.conversation_id,
            priority: alertData.priority,
            issue_count: alertData.details.issues.length,
            issue_types: alertData.details.issues.map(issue => issue.type),
            confidence: alertData.details.confidence,
            timestamp: new Date().toISOString()
        };
        
        // Send to analytics service
        this.sendAnalyticsEvent('quality_notification', eventData);
    }
    
    // Track user actions on notifications
    trackUserAction(action, alertData) {
        const actionData = {
            action_type: action,
            conversation_id: alertData.conversation_id,
            notification_id: alertData.metadata?.notification_id,
            timestamp: new Date().toISOString()
        };
        
        this.sendAnalyticsEvent('quality_notification_action', actionData);
    }
    
    async sendAnalyticsEvent(eventName, eventData) {
        try {
            await fetch('/api/analytics/track', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Authorization-Token': this.config.authToken
                },
                body: JSON.stringify({
                    event: eventName,
                    data: eventData
                })
            });
        } catch (error) {
            console.error('Failed to send analytics event:', error);
        }
    }
}
```

---

## 🚀 **Complete Integration Example**

```javascript
// Initialize the complete notification system
class CockpitQualityNotificationSystem {
    constructor(config) {
        this.config = config;
        this.notificationManager = new QualityNotificationManager(config);
        this.persistence = new NotificationPersistence();
        this.analytics = new QualityAnalytics(config);
        this.isInitialized = false;
    }
    
    // Initialize system
    async initialize() {
        if (this.isInitialized) return;
        
        // Set up UI container
        this.createNotificationContainer();
        
        // Set up global styles
        this.injectStyles();
        
        // Set up page lifecycle handlers
        this.setupPageHandlers();
        
        this.isInitialized = true;
        console.log('Cockpit Quality Notification System initialized');
    }
    
    // Start monitoring for a conversation
    async startMonitoring(conversationId) {
        await this.notificationManager.initializeForConversation(conversationId);
        
        // Override the quality alert handler
        this.notificationManager.handleQualityAlert = (alertData) => {
            // Display notification
            this.displayNotification(alertData);
            
            // Save for history
            this.persistence.saveNotification(alertData);
            
            // Track analytics
            this.analytics.trackQualityEvent('notification_received', alertData);
        };
    }
    
    // Display notification with full functionality
    displayNotification(alertData) {
        const notificationElement = this.createNotificationElement(alertData);
        
        // Add to container
        const container = document.getElementById('quality-notification-container');
        container.appendChild(notificationElement);
        
        // Animate in
        setTimeout(() => notificationElement.classList.add('show'), 100);
        
        // Set up auto-dismiss if configured
        if (alertData.display_options.auto_dismiss && alertData.display_options.dismiss_timeout > 0) {
            setTimeout(() => {
                this.dismissNotification(notificationElement);
            }, alertData.display_options.dismiss_timeout);
        }
    }
    
    // Create notification UI element
    createNotificationElement(alertData) {
        // Implementation from earlier examples
        // ... (notification creation code)
    }
    
    // Handle user actions
    handleUserAction(action, alertData) {
        // Track the action
        this.analytics.trackUserAction(action, alertData);
        
        // Perform the action
        switch (action) {
            case 'regenerate':
                this.regenerateResponse(alertData.conversation_id);
                break;
            case 'modify_query':
                this.showQueryModification(alertData);
                break;
            case 'view_details':
                this.showDetailedAnalysis(alertData);
                break;
            case 'dismiss':
                // Just track the dismissal
                break;
        }
    }
    
    // Clean up when done
    cleanup() {
        this.notificationManager.cleanup();
    }
}

// Usage example
const qualitySystem = new CockpitQualityNotificationSystem({
    apiBaseUrl: 'https://your-api-domain.com',
    wsBaseUrl: 'wss://your-api-domain.com',
    authToken: 'your-auth-token',
    userEmail: 'user@company.com'
});

// Initialize system when page loads
document.addEventListener('DOMContentLoaded', async () => {
    await qualitySystem.initialize();
});

// Start monitoring when user begins a conversation
async function startNewConversation(conversationId) {
    await qualitySystem.startMonitoring(conversationId);
}

// Clean up when page unloads
window.addEventListener('beforeunload', () => {
    qualitySystem.cleanup();
});
```

---

## 📋 **Implementation Checklist**

### **Frontend Requirements**
- [ ] Include WebSocket client library
- [ ] Set up notification container in DOM
- [ ] Implement notification display UI
- [ ] Handle user action buttons
- [ ] Add responsive styles for mobile
- [ ] Implement connection lifecycle management
- [ ] Add error handling for connection failures
- [ ] Test notification display across browsers

### **Integration Requirements**
- [ ] Configure WebSocket endpoint URL
- [ ] Set up authentication tokens
- [ ] Implement conversation ID tracking
- [ ] Add notification persistence (optional)
- [ ] Integrate with analytics (optional)
- [ ] Add accessibility features
- [ ] Test with real quality notifications
- [ ] Validate mobile responsiveness

### **User Experience Requirements**
- [ ] Clear visual hierarchy for different priority levels
- [ ] Intuitive action buttons with clear labels
- [ ] Smooth animations and transitions
- [ ] Proper contrast ratios for accessibility
- [ ] Keyboard navigation support
- [ ] Screen reader compatibility
- [ ] Loading states for user actions
- [ ] Error message handling

---

## 🎯 **Best Practices**

1. **Performance**
   - Limit concurrent WebSocket connections
   - Implement proper cleanup on page unload
   - Use efficient DOM manipulation
   - Debounce rapid notifications

2. **Accessibility**
   - Include proper ARIA labels
   - Ensure keyboard navigation
   - Provide screen reader announcements
   - Meet color contrast requirements

3. **User Experience**
   - Use clear, non-technical language
   - Provide actionable recommendations
   - Show progress for long-running actions
   - Allow users to control notification preferences

4. **Error Handling**
   - Gracefully handle connection failures
   - Provide fallback notification methods
   - Show clear error messages
   - Implement retry mechanisms

5. **Testing**
   - Test across different browsers
   - Validate mobile responsiveness
   - Test with screen readers
   - Verify WebSocket connection stability

---

This guide provides everything a frontend designer needs to implement real-time quality notifications from the LLM response review system. The WebSocket integration handles all the technical details while providing flexible UI components that can be customized to match your application's design system.