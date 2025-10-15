"""
WebSocket router for real-time notifications.

This module provides WebSocket endpoints for establishing real-time connections
between clients and server for receiving response review notifications.
Includes comprehensive connection lifecycle management and reconnection support.
"""

import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect

from app.routers import get_bearer_token, get_user_email
from app.utils.logger import get_logger, transaction_context, user_context
from app.utils.websocket_manager import connection_manager

router = APIRouter()
logger = get_logger()

# WebSocket connection configuration constants
HEARTBEAT_INTERVAL = 5  # seconds
CONNECTION_TIMEOUT = 300  # 5 minutes
MAX_RECONNECTION_ATTEMPTS = 5
RECONNECTION_DELAY = 2  # seconds between reconnection attempts


async def send_heartbeat(websocket: WebSocket, user_email: str, conversation_id: str) -> bool:
    """
    Send heartbeat message to maintain connection alive.
    
    Also checks Redis for any pending notifications and sends them if found.

    Args:
        websocket: The WebSocket connection
        user_email: User identifier
        conversation_id: Conversation identifier

    Returns:
        bool: True if heartbeat sent successfully, False otherwise
    """
    try:
        user_email = user_email.lower()
        # Log instance details before sending heartbeat
        logger.info(f"DEBUG HEARTBEAT: ConnectionManager Instance ID: {connection_manager.instance_id}"
                    f"DEBUG HEARTBEAT: Active connections users: {list(connection_manager.active_connections.keys())}"
                    )
        if user_email in connection_manager.active_connections:
            logger.info(f"DEBUG HEARTBEAT: User '{user_email}' conversations: {list(connection_manager.active_connections[user_email].keys())}")
        else:
            logger.info(f"DEBUG HEARTBEAT: User '{user_email}' not found in active connections")
        
        # CRITICAL: Check Redis for pending notifications before sending heartbeat
        notification_delivered = await connection_manager.check_and_send_pending_notification(
            user_id=user_email,
            conversation_id=conversation_id
        )
        
        if notification_delivered:
            logger.info(
                f"Pending notification delivered during heartbeat check for user {user_email}, "
                f"conversation {conversation_id}"
            )
            # Don't send heartbeat if notification was delivered - connection might be closing
            return True
        
        # Send regular heartbeat
        heartbeat_message = {
            "type": "heartbeat",
            "timestamp": datetime.now().isoformat(),
            "conversation_id": conversation_id,
            "user_id": user_email,
            "instance_id": connection_manager.instance_id,
            "active_users": list(connection_manager.active_connections.keys()),
            "user_conversations": list(connection_manager.active_connections.get(user_email, {}).keys())
        }
        await websocket.send_json(heartbeat_message)
        logger.debug(f"Heartbeat sent to user {user_email}, conversation {conversation_id}")
        return True
    except Exception as e:
        logger.warning(f"Failed to send heartbeat to user {user_email}, conversation {conversation_id}: {e}")
        return False


async def handle_connection_lifecycle(websocket: WebSocket, user_email: str, conversation_id: str) -> None:
    """
    Handle the complete WebSocket connection lifecycle including heartbeat and message processing.

    For response review notifications, the connection waits for a notification to be delivered,
    then closes gracefully after a brief delay to allow client processing.

    Args:
        websocket: The WebSocket connection
        user_email: User identifier
        conversation_id: Conversation identifier
    """
    last_heartbeat = datetime.now()
    consecutive_failures = 0
    connection_start_time = datetime.now()

    # Maximum time to keep connection alive waiting for notifications (5 minutes)
    max_connection_time = 300

    try:
        while True:
            try:
                # Check if connection still exists in manager - prevents zombie heartbeat loops
                if not connection_manager.is_connected(user_email, conversation_id):
                    logger.info(
                        f"Connection removed from manager for user {user_email}, conversation {conversation_id}. "
                        f"Exiting lifecycle loop. Duration: {(datetime.now() - connection_start_time).total_seconds():.2f}s"
                    )
                    break

                # Check if maximum connection time exceeded
                connection_duration = (datetime.now() - connection_start_time).total_seconds()
                if connection_duration > max_connection_time:
                    logger.info(
                        f"Connection timeout reached for user {user_email}, conversation {conversation_id}. "
                        f"Duration: {connection_duration:.2f}s"
                    )
                    await websocket.send_json({
                        "type": "connection_timeout",
                        "message": "Connection closing due to timeout",
                        "timestamp": datetime.now().isoformat()
                    })
                    break

                # Check if it's time to send a heartbeat
                now = datetime.now()
                if (now - last_heartbeat).total_seconds() >= HEARTBEAT_INTERVAL:
                    # Double-check connection exists before sending heartbeat
                    if connection_manager.is_connected(user_email, conversation_id):
                        logger.info(
                            f"DEBUG:"
                            f"Sending heartbeat to user {user_email}, conversation {conversation_id}. "
                            f"Connection active for {connection_duration:.2f}s"
                        )
                        heartbeat_success = await send_heartbeat(websocket, user_email, conversation_id)
                        if heartbeat_success:
                            last_heartbeat = now
                            consecutive_failures = 0
                        else:
                            consecutive_failures += 1
                            logger.warning(
                                f"Heartbeat failed for user {user_email}, conversation {conversation_id}. "
                                f"Consecutive failures: {consecutive_failures}"
                            )
                            if consecutive_failures >= 3:
                                logger.error(
                                    f"Multiple heartbeat failures ({consecutive_failures}) for user {user_email}, "
                                    f"conversation {conversation_id}. Closing connection."
                                )
                                break
                    else:
                        logger.info(
                            f"Skipping heartbeat - connection no longer in manager for user {user_email}, "
                            f"conversation {conversation_id}. Exiting lifecycle loop."
                        )
                        break

                # Wait for messages from client with timeout
                try:
                    data = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)

                    # Handle different message types
                    await handle_client_message(websocket, data, user_email, conversation_id)
                    consecutive_failures = 0  # Reset failure count on successful message

                    # Check if this was a close request
                    if isinstance(data, str) and "close" in data.lower():
                        logger.info(
                            f"Client requested connection close: user {user_email}, conversation {conversation_id}. "
                            f"Duration: {connection_duration:.2f}s"
                        )
                        break

                except asyncio.TimeoutError:
                    # Timeout is normal, continue the loop
                    continue
                except WebSocketDisconnect:
                    logger.info(
                        f"Client disconnected gracefully: user {user_email}, conversation {conversation_id}. "
                        f"Duration: {connection_duration:.2f}s"
                    )
                    break

            except Exception as e:
                logger.error(
                    f"Error in connection lifecycle for user {user_email}, conversation {conversation_id}: {e}. "
                    f"Consecutive failures: {consecutive_failures + 1}"
                )
                consecutive_failures += 1

                # If too many consecutive failures, close connection
                if consecutive_failures >= MAX_RECONNECTION_ATTEMPTS:
                    logger.error(
                        f"Too many failures ({consecutive_failures}) for user {user_email}, "
                        f"conversation {conversation_id}. Closing connection."
                    )
                    break

                # Wait before next attempt
                await asyncio.sleep(RECONNECTION_DELAY)

    except Exception as e:
        logger.error(
            f"Fatal error in connection lifecycle for user {user_email}, conversation {conversation_id}: {e}. "
            f"Duration: {(datetime.now() - connection_start_time).total_seconds():.2f}s"
        )


async def handle_client_message(websocket: WebSocket, message: str, user_email: str, conversation_id: str) -> None:
    """
    Handle different types of messages from the client.

    Args:
        websocket: The WebSocket connection
        message: The received message
        user_email: User identifier
        conversation_id: Conversation identifier
    """
    try:
        # Try to parse as JSON first
        try:
            message_data = json.loads(message)
            message_type = message_data.get("type", "unknown")

            if message_type == "ping":
                # Respond to ping with pong
                pong_response = {"type": "pong", "timestamp": datetime.now().isoformat(), "original_timestamp": message_data.get("timestamp")}
                await websocket.send_json(pong_response)
                logger.debug(f"Responded to ping from user {user_email}, conversation {conversation_id}")

            elif message_type == "connection_test":
                # Respond to connection test
                test_response = {
                    "type": "connection_test_response",
                    "status": "connected",
                    "timestamp": datetime.now().isoformat(),
                    "user_email": user_email,
                    "conversation_id": conversation_id,
                }
                await websocket.send_json(test_response)
                logger.debug(f"Responded to connection test from user {user_email}, conversation {conversation_id}")

            elif message_type == "subscribe_notifications":
                # Handle subscription to specific notification types
                notification_types = message_data.get("notification_types", ["response_issue"])
                response = {"type": "subscription_confirmed", "subscribed_types": notification_types, "timestamp": datetime.now().isoformat()}
                await websocket.send_json(response)
                logger.info(f"User {user_email} subscribed to notifications: {notification_types}")

            else:
                logger.debug(f"Unknown message type '{message_type}' from user {user_email}, conversation {conversation_id}")

        except json.JSONDecodeError:
            # Handle simple text messages
            if message.strip().lower() == "ping":
                await websocket.send_text("pong")
                logger.debug(f"Ping/pong exchange with user {user_email}, conversation {conversation_id}")
            else:
                logger.debug(f"Received text message from user {user_email}: {message[:100]}...")

    except Exception as e:
        logger.error(f"Error handling client message from user {user_email}, conversation {conversation_id}: {e}")


def get_connection_error_code(error: Exception) -> int:
    """
    Get appropriate WebSocket close code based on error type.

    Args:
        error: The exception that occurred

    Returns:
        int: WebSocket close code
    """
    if isinstance(error, WebSocketDisconnect):
        return 1000  # Normal closure
    elif "authentication" in str(error).lower():
        return 1008  # Policy violation
    elif "timeout" in str(error).lower():
        return 1001  # Going away
    else:
        return 1011  # Internal error


@router.websocket("/ws/{conversation_id}")
async def websocket_endpoint(
    websocket: WebSocket, conversation_id: str, token: str = Query(..., description="Authorization token"), user_email: str = Query(..., description="User's email address")
):
    """
    Enhanced WebSocket endpoint for real-time notifications with full lifecycle management.

    Establishes a WebSocket connection for a specific conversation and user with:
    - Automatic heartbeat to maintain connection
    - Reconnection logic and error recovery
    - Comprehensive message handling
    - Connection health monitoring

    Args:
        websocket: The WebSocket connection object
        conversation_id: The conversation identifier
        token: Authorization token (can be empty string in test environments)
        user_email: User's email address (can be empty string in test environments)

    WebSocket Events:
        - Connection established when client connects
        - Heartbeat messages sent every 30 seconds
        - Notifications sent when response quality issues are detected
        - Connection closed when client disconnects or on error

    Client Message Types:
        - ping/pong: Connection health check
        - connection_test: Test connection status
        - subscribe_notifications: Subscribe to specific notification types

    Server Message Types:
        - heartbeat: Regular connection health messages
        - response_issue: Quality issue notifications
        - pong: Response to ping messages
        - connection_test_response: Response to connection tests
        - subscription_confirmed: Confirmation of notification subscription
    """
    # Set logging context
    transaction_context.set(conversation_id)
    user_context.set(user_email)

    # Enhanced authentication validation
    if token is None or user_email is None:
        error_msg = f"WebSocket connection rejected: missing authentication parameters for conversation {conversation_id}"
        logger.warning(error_msg)
        await websocket.close(code=1008, reason="Authentication required")
        return

    # Log connection attempt with additional context
    logger.info(f"WebSocket connection attempt for user {user_email}, conversation {conversation_id} (token provided: {bool(token)})")

    connection_start_time = datetime.now()
    connection_successful = False

    try:
        # Establish connection using connection manager
        connection_successful = await connection_manager.connect(websocket, user_email, conversation_id)

        if not connection_successful:
            error_msg = f"Failed to establish WebSocket connection for user {user_email}, conversation {conversation_id}"
            logger.error(error_msg)
            await websocket.close(code=1011, reason="Connection failed")
            return

        # Send welcome message to confirm connection
        welcome_message = {
            "type": "connection_established",
            "conversation_id": conversation_id,
            "timestamp": connection_start_time.isoformat(),
            "heartbeat_interval": HEARTBEAT_INTERVAL,
            "supported_message_types": ["ping", "connection_test", "subscribe_notifications"],
        }
        await websocket.send_json(welcome_message)
        logger.info(f"WebSocket connection established for user {user_email}, conversation {conversation_id}")

        # Handle the complete connection lifecycle
        await handle_connection_lifecycle(websocket, user_email, conversation_id)

    except WebSocketDisconnect as e:
        disconnect_code = getattr(e, "code", 1000)
        disconnect_reason = getattr(e, "reason", "Client disconnected")
        logger.info(f"WebSocket disconnected for user {user_email}, conversation {conversation_id} - Code: {disconnect_code}, Reason: {disconnect_reason}")

    except Exception as e:
        error_code = get_connection_error_code(e)
        logger.error(f"Unexpected error in WebSocket connection for user {user_email}, conversation {conversation_id}: {e}")

        try:
            # Attempt graceful closure with appropriate error code
            await websocket.close(code=error_code, reason="Internal server error")
        except Exception as close_error:
            logger.debug(f"Error during connection closure: {close_error}")  # Connection might already be closed

    finally:
        # Clean up connection and log connection duration
        connection_manager.disconnect(user_email, conversation_id)

        if connection_successful:
            connection_duration = (datetime.now() - connection_start_time).total_seconds()
            logger.info(f"WebSocket connection cleanup completed for user {user_email}, conversation {conversation_id} (Duration: {connection_duration:.2f}s)")
        else:
            logger.info(f"WebSocket connection cleanup completed for user {user_email}, conversation {conversation_id} (Connection failed)")


@router.get("/ws/status/{conversation_id}")
async def get_connection_status(conversation_id: str, user_email: str = Depends(get_user_email), bearer_token: str = Depends(get_bearer_token)):
    """
    Get the current connection status for a specific user and conversation.

    Args:
        conversation_id: The conversation identifier
        user_email: User's email address (from authentication header)
        bearer_token: Authorization token (from authentication header)

    Returns:
        dict: Connection status information
    """
    try:
        is_connected = connection_manager.is_connected(user_email, conversation_id)
        user_connections = connection_manager.get_user_connections(user_email)

        return {
            "conversation_id": conversation_id,
            "user_email": user_email,
            "is_connected": is_connected,
            "total_user_connections": len(user_connections),
            "all_user_conversations": list(user_connections.keys()),
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        logger.error(f"Error getting connection status for user {user_email}, conversation {conversation_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to get connection status")


@router.get("/ws/health")
async def websocket_health():
    """
    Health check endpoint for WebSocket service.

    Returns current connection statistics and service health status.

    Returns:
        dict: Health status and connection metrics
    """
    try:
        connection_count = connection_manager.get_connection_count()
        user_count = connection_manager.get_user_count()

        return {
            "status": "healthy",
            "service": "websocket",
            "active_connections": connection_count,
            "connected_users": user_count,
            "timestamp": datetime.now().isoformat(),
            "configuration": {
                "heartbeat_interval": HEARTBEAT_INTERVAL,
                "connection_timeout": CONNECTION_TIMEOUT,
                "max_reconnection_attempts": MAX_RECONNECTION_ATTEMPTS,
                "reconnection_delay": RECONNECTION_DELAY,
            },
        }
    except Exception as e:
        logger.error(f"WebSocket health check failed: {e}")
        raise HTTPException(status_code=503, detail="WebSocket service unavailable")


@router.post("/ws/reconnect/{conversation_id}")
async def trigger_reconnection(
    conversation_id: str,
    user_email: str = Depends(get_user_email),
    bearer_token: str = Depends(get_bearer_token),
    force: bool = Query(False, description="Force disconnect existing connection"),
):
    """
    Trigger reconnection for a specific user and conversation.

    This endpoint can be used by clients to force a reconnection or
    to clean up stale connections.

    Args:
        conversation_id: The conversation identifier
        user_email: User's email address (from authentication header)
        bearer_token: Authorization token (from authentication header)
        force: Whether to force disconnect existing connection

    Returns:
        dict: Reconnection status and instructions
    """
    try:
        is_connected = connection_manager.is_connected(user_email, conversation_id)

        if is_connected and force:
            # Force disconnect existing connection
            connection_manager.disconnect(user_email, conversation_id)
            logger.info(f"Forced disconnection for user {user_email}, conversation {conversation_id}")

        reconnection_info = {
            "conversation_id": conversation_id,
            "user_email": user_email,
            "was_connected": is_connected,
            "forced_disconnect": force and is_connected,
            "reconnection_url": f"/ws/{conversation_id}",
            "recommended_delay": RECONNECTION_DELAY,
            "timestamp": datetime.now().isoformat(),
        }

        return reconnection_info

    except Exception as e:
        logger.error(f"Error during reconnection trigger for user {user_email}, conversation {conversation_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to trigger reconnection")
