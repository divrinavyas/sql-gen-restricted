# Response Review System with WebSocket Notifications Implementation Plan

## Overview

This document outlines the implementation plan for adding a background LLM response review system with WebSocket notifications to the Cockpit GenAI Restricted Query Service. The system will automatically review generated responses for quality issues and notify users via WebSockets if improvements are needed.

## Concise Summary

### **Epic/Feature Title:**
**Response Review System with WebSocket Notifications**

### **Description:**
Implement a background LLM response review system that automatically analyzes query responses for quality issues and sends real-time notifications to users via WebSockets when improvements are needed.

### **Business Value:**
- Proactive quality feedback to users
- Improved user experience with real-time notifications
- Enhanced response accuracy through automated review
- Non-blocking implementation maintains current performance

### **High-Level Acceptance Criteria:**
- [ ] WebSocket connections established and maintained reliably per user/conversation
- [ ] Background LLM review service analyzes responses without blocking main query flow
- [ ] Real-time notifications sent to users when response quality issues are detected
- [ ] System performance remains unaffected (no impact on main query execution)
- [ ] Authentication and security measures implemented for WebSocket connections
- [ ] Comprehensive test coverage (>80%) for new components

### **Key Deliverables:**
1. **WebSocket Connection Manager** - Manages real-time user connections
2. **Response Review Service** - LLM-based background response analysis
3. **Background Task Integration** - Non-blocking review orchestration
4. **WebSocket Router & Endpoints** - API endpoints for WebSocket connections
5. **Frontend Integration Examples** - JavaScript client-side implementation
6. **Configuration & Security** - Feature toggles, auth, and monitoring

### **Technical Implementation:**
- **Backend**: FastAPI WebSocket support, background tasks
- **LLM Integration**: Existing PepXLlama service for response review
- **Authentication**: Reuse existing token-based auth patterns
- **Dependencies**: `fastapi[websockets]`, existing LLM service

### **Dependencies:**
- Existing PepXLlama service
- Current authentication system
- FastAPI framework
- Background task processing capability

## System Architecture Overview

The implementation adds three main components to the existing system:
1. **WebSocket Connection Manager** - Manages real-time connections between clients and server
2. **Response Review Service** - Uses LLM to analyze response quality in the background
3. **Background Task Orchestration** - Coordinates the review process without blocking main query flow

## Detailed Technical Implementation

### 1. WebSocket Connection Management

Create a centralized connection manager to handle WebSocket connections per user and conversation:

```python
from typing import Dict, Set, Optional
from fastapi import WebSocket
from app.utils.logger import get_logger

logger = get_logger()

class ConnectionManager:
    def __init__(self):
        # Store connections by user_id -> {conversation_id -> websocket}
        self.active_connections: Dict[str, Dict[str, WebSocket]] = {}
        
    async def connect(self, websocket: WebSocket, user_id: str, conversation_id: str):
        """Connect and store a websocket connection by user and conversation."""
        await websocket.accept()
        
        if user_id not in self.active_connections:
            self.active_connections[user_id] = {}
        
        self.active_connections[user_id][conversation_id] = websocket
        logger.info(f"WebSocket connected for user {user_id}, conversation {conversation_id}")
        
    def disconnect(self, user_id: str, conversation_id: str):
        """Remove a websocket connection."""
        if user_id in self.active_connections:
            if conversation_id in self.active_connections[user_id]:
                del self.active_connections[user_id][conversation_id]
                logger.info(f"WebSocket disconnected for user {user_id}, conversation {conversation_id}")
                
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
    
    async def send_notification(self, user_id: str, conversation_id: str, message: dict):
        """Send notification to a specific user's conversation websocket."""
        if (user_id in self.active_connections and 
            conversation_id in self.active_connections[user_id]):
            try:
                websocket = self.active_connections[user_id][conversation_id]
                await websocket.send_json(message)
                logger.info(f"Notification sent to user {user_id}, conversation {conversation_id}")
                return True
            except Exception as e:
                logger.error(f"Failed to send notification: {e}")
                self.disconnect(user_id, conversation_id)
        return False

# Create a global instance
connection_manager = ConnectionManager()
```

### 2. WebSocket Endpoint Implementation

```python
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from app.utils.websocket_manager import connection_manager
from app.routers import get_bearer_token, get_user_email
from app.utils.logger import get_logger, transaction_context, user_context

router = APIRouter()
logger = get_logger()

@router.websocket("/ws/{conversation_id}")
async def websocket_endpoint(
    websocket: WebSocket, 
    conversation_id: str,
    token: str = Query(...),
    user_email: str = Query(...)
):
    # Simple auth check (in production you'd validate the token properly)
    if not token or not user_email:
        await websocket.close(code=1008)  # Policy violation
        return
    
    # Set context for logging
    transaction_context.set(conversation_id)
    user_context.set(user_email)
    
    try:
        await connection_manager.connect(websocket, user_email, conversation_id)
        
        # Keep the connection alive
        while True:
            # Wait for any message from client (mostly ping/pong)
            data = await websocket.receive_text()
            
    except WebSocketDisconnect:
        connection_manager.disconnect(user_email, conversation_id)
```

### 3. Response Review Service

```python
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
from app.services.query_llama import PepXLlama
from app.models.query import FinalResponse
from app.utils.logger import get_logger
from app.utils.websocket_manager import connection_manager

logger = get_logger()

class ResponseReviewService:
    def __init__(self):
        self.llm_client = PepXLlama()
    
    async def review_response(self, 
                              response: FinalResponse, 
                              original_query: str, 
                              user_email: str, 
                              conversation_id: str) -> None:
        """
        Review the response for potential issues and notify the user if found.
        This runs as a background task.
        """
        try:
            logger.info(f"Starting background review of response for conversation {conversation_id}")
            
            # Extract response content for review
            response_to_review = {
                "original_query": original_query,
                "summary": response.summary if hasattr(response, "summary") else "",
                "sql_outputs": response.sql_outputs if hasattr(response, "sql_outputs") else [],
                "tables": response.tables if hasattr(response, "tables") else []
            }
            
            # Create review prompt for LLM
            prompt = self._create_review_prompt(response_to_review)
            
            # Send to LLM for review
            review_result = await self.llm_client.get_completion(prompt)
            
            # Parse the result to determine if there are issues
            issues_found = self._parse_review_result(review_result)
            
            if issues_found:
                # Send notification via WebSocket
                await self._send_notification(user_email, conversation_id, issues_found)
                logger.info(f"Response issues found and notification sent for conversation {conversation_id}")
            else:
                logger.info(f"No issues found in response for conversation {conversation_id}")
                
        except Exception as e:
            logger.error(f"Error in response review: {str(e)}")
    
    def _create_review_prompt(self, response_data: Dict[str, Any]) -> str:
        """Create a prompt for the LLM to review the response."""
        return f"""
        You are a critical reviewer of AI-generated responses. Review this response to a business query.
        
        Original query: {response_data['original_query']}
        
        Response summary: {response_data['summary']}
        
        Tables/Data provided: {response_data['tables']}
        
        SQL queries executed: {str(response_data['sql_outputs'])}
        
        Your task is to identify any issues with this response including:
        1. Factual inconsistencies between the data and summary
        2. Logical errors or contradictions
        3. Missing important information from the data
        4. Misinterpretation of the original query
        5. Incomplete or unclear explanations
        
        If you find any issues, output a JSON object with this format:
        {{
            "has_issues": true,
            "issues": [
                {{
                    "issue_type": "<issue type from list above>",
                    "description": "<brief description of the issue>"
                }}
            ],
            "suggestion": "<suggestion for the user to rephrase or clarify>"
        }}
        
        If no issues are found, output:
        {{
            "has_issues": false
        }}
        
        Respond only with the JSON object, no additional text.
        """
    
    def _parse_review_result(self, review_result: str) -> Optional[Dict]:
        """Parse the LLM review result to extract issues."""
        try:
            import json
            # Clean the result to ensure it's valid JSON
            result_text = review_result.strip()
            if result_text.startswith("```json"):
                result_text = result_text[7:]
            if result_text.endswith("```"):
                result_text = result_text[:-3]
                
            result = json.loads(result_text.strip())
            
            if result.get("has_issues", False):
                return result
            return None
        except Exception as e:
            logger.error(f"Error parsing review result: {str(e)}")
            return None
    
    async def _send_notification(self, user_email: str, conversation_id: str, issues: Dict) -> None:
        """Send notification to the user about identified issues."""
        notification = {
            "type": "response_issue",
            "conversation_id": conversation_id,
            "timestamp": str(datetime.now()),
            "issues": issues.get("issues", []),
            "suggestion": issues.get("suggestion", "Consider rephrasing your query for better results.")
        }
        
        await connection_manager.send_notification(user_email, conversation_id, notification)

# Create a global instance
response_reviewer = ResponseReviewService()
```

### 4. Updated Query Execution Flow

The main query endpoint needs minimal changes to add the background review task:

```python
# In app/routers/queries.py - Add these imports
from fastapi import BackgroundTasks
from app.services.response_review_service import response_reviewer

# Update the execute_query function signature
async def execute_query(
    payload: QueryPayload,
    background_tasks: BackgroundTasks,  # Add this parameter
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    # ... existing code ...
    
    # After successful response creation, add this before return:
    background_tasks.add_task(
        response_reviewer.review_response,
        response=response,
        original_query=payload.query,
        user_email=userid,
        conversation_id=payload.conversation_id
    )
    
    return response
```

### 5. Client-Side Implementation Example

Frontend WebSocket integration example:

```javascript
// Example client-side JavaScript
function connectToResponseReviewSocket(conversationId, token, userEmail) {
  const socket = new WebSocket(`wss://your-api-domain/ws/${conversationId}?token=${token}&user_email=${userEmail}`);
  
  socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    
    if (data.type === "response_issue") {
      // Show notification to user
      showNotification({
        title: "Response Quality Alert",
        message: data.suggestion,
        details: data.issues.map(i => `${i.issue_type}: ${i.description}`).join('\n'),
        type: "warning"
      });
    }
  };
  
  socket.onclose = () => {
    // Reconnect logic
    setTimeout(() => connectToResponseReviewSocket(conversationId, token, userEmail), 5000);
  };
  
  return socket;
}

// When a query is submitted, connect to the WebSocket
function onQuerySubmit(query, conversationId) {
  // Normal API call to submit query
  submitQuery(query, conversationId);
  
  // Connect to WebSocket for notifications
  const socket = connectToResponseReviewSocket(
    conversationId,
    getUserToken(),
    getUserEmail()
  );
  
  // Store socket reference
  activeConnections[conversationId] = socket;
}
```

## Process Flow Summary

1. **User submits query** → REST API `/api/v2/execute_query`
2. **System processes query** → Normal pipeline execution
3. **Response sent to user** → Immediate response delivery
4. **Background task triggered** → Response review starts asynchronously
5. **LLM analyzes response** → Quality assessment performed
6. **Issues detected** → WebSocket notification sent to client
7. **User notified** → Suggestion to rephrase query displayed

## Key Benefits

- **Non-blocking**: Review happens after response delivery
- **Real-time feedback**: Immediate notification of potential issues
- **User experience**: Proactive quality improvement suggestions
- **Scalable**: Background processing doesn't affect main query performance
- **Maintainable**: Modular design with clear separation of concerns

## Configuration Requirements

### Environment Variables
- `WEBSOCKET_ENABLED`: Enable/disable WebSocket functionality
- `REVIEW_SERVICE_ENABLED`: Enable/disable background review
- `LLM_REVIEW_TIMEOUT`: Timeout for review LLM calls (default: 30s)

### Dependencies
- `fastapi[websockets]`: WebSocket support
- Existing LLM service integration
- Background task processing

## Security Considerations

- **Authentication**: WebSocket connections require valid tokens
- **Rate limiting**: Prevent WebSocket connection abuse
- **Input validation**: Sanitize all WebSocket messages
- **Error handling**: Graceful degradation if WebSocket fails

## Monitoring & Logging

- Track WebSocket connection metrics
- Log review task execution times
- Monitor notification delivery success rates
- Alert on high error rates in review service

## Testing Strategy

1. **Unit Tests**
   - ConnectionManager functionality
   - ResponseReviewService logic
   - Notification formatting

2. **Integration Tests**
   - WebSocket connection lifecycle
   - Background task execution
   - End-to-end notification flow

3. **Performance Tests**
   - WebSocket connection limits
   - Background task impact on system resources
   - Review service response times

## Implementation Resources

### Related Documentation
- **Task Breakdown**: See `response_review_websocket_tasks.md` for detailed task tracking and project management
- **API Reference**: Will be updated in `api_reference.md` during implementation
- **Architecture**: Will be updated in `architecture.md` to reflect new components

### Next Steps
1. Review the detailed task breakdown in `response_review_websocket_tasks.md`
2. Begin with Phase 1 tasks (T001-T003) for core infrastructure
3. Follow the implementation timeline and dependencies outlined in the task document

---

*Implementation Date: September 8, 2025*
*Version: 1.0*
*Status: Planning Phase*
*Detailed Tasks: See response_review_websocket_tasks.md*
