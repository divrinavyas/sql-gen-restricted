"""
WebSocket Connection Manager for real-time notifications.

This module provides the ConnectionManager class for managing WebSocket connections
between clients and server, organized by user_id and conversation_id.

Uses Redis as a fallback notification queue when WebSocket connections are on different pods.
"""

import asyncio
from datetime import datetime
from typing import Dict, Optional

from fastapi import WebSocket

from app.utils.logger import get_logger

logger = get_logger()


class ConnectionManager:
    """
    Manages WebSocket connections for real-time notifications.

    Connections are stored hierarchically by user_id and conversation_id:
    active_connections[user_id][conversation_id] = websocket

    This allows sending notifications to specific user/conversation combinations.
    
    When a notification cannot be sent locally (connection on different pod),
    it is stored in Redis and delivered during the next heartbeat check.
    """

    def __init__(self):
        """Initialize the connection manager with empty connection storage."""
        # Store connections by user_id -> {conversation_id -> websocket}
        self.active_connections: Dict[str, Dict[str, WebSocket]] = {}
        # Unique instance ID to track which container/instance is handling connections
        self.instance_id = id(self)
        # Redis adaptor will be initialized when needed
        self._redis_adaptor: Optional[any] = None

    def _get_redis_adaptor(self):
        """
        Lazy initialization of Redis adaptor.
        
        Returns:
            RedisAdaptor instance or None if initialization fails
        """
        if self._redis_adaptor is None:
            try:
                from app.utils.redis_connector import RedisAdaptor
                self._redis_adaptor = RedisAdaptor(logger)
                logger.info("Redis adaptor initialized for WebSocket notification queue")
            except Exception as e:
                logger.error(f"Failed to initialize Redis adaptor: {e}")
                return None
        return self._redis_adaptor

    async def connect(self, websocket: WebSocket, user_id: str, conversation_id: str) -> bool:
        """
        Connect and store a websocket connection by user and conversation.

        Args:
            websocket: The WebSocket connection object
            user_id: The user's email or identifier
            conversation_id: The conversation identifier

        Returns:
            bool: True if connection was successful, False otherwise
        """
        try:
            user_id = user_id.lower()
            await websocket.accept()

            # Initialize user's connection dict if not exists
            if user_id not in self.active_connections:
                self.active_connections[user_id] = {}

            # Store the connection
            self.active_connections[user_id][conversation_id] = websocket

            logger.info(f"WebSocket connected for user {user_id}, conversation {conversation_id}")
            logger.info(f"DEBUG: Active connections: {list(self.active_connections.keys())}")
            logger.info(f"DEBUG: User {user_id} connections: {list(self.active_connections[user_id].keys())}")
            return True

        except Exception as e:
            logger.error(f"Failed to connect WebSocket for user {user_id}, conversation {conversation_id}: {e}")
            return False

    def disconnect(self, user_id: str, conversation_id: str) -> bool:
        """
        Remove a websocket connection.

        Args:
            user_id: The user's email or identifier
            conversation_id: The conversation identifier

        Returns:
            bool: True if connection was found and removed, False otherwise
        """
        try:
            if user_id in self.active_connections:
                if conversation_id in self.active_connections[user_id]:
                    del self.active_connections[user_id][conversation_id]
                    logger.info(f"WebSocket disconnected for user {user_id}, conversation {conversation_id}")

                    # Clean up empty user dict
                    if not self.active_connections[user_id]:
                        del self.active_connections[user_id]
                        logger.debug(f"Removed empty connection dict for user {user_id}")

                    return True
                else:
                    logger.warning(f"Conversation {conversation_id} not found for user {user_id}")
            else:
                logger.warning(f"User {user_id} not found in active connections")

            return False

        except Exception as e:
            logger.error(f"Error during disconnect for user {user_id}, conversation {conversation_id}: {e}")
            return False

    async def send_notification(self, user_id: str, conversation_id: str, message: dict, auto_close: bool = True) -> bool:
        """
        Send notification to a specific user's conversation websocket.
        
        If WebSocket connection is found locally, sends immediately.
        If not found, stores in Redis for delivery during next heartbeat check.

        Args:
            user_id: The user's email or identifier
            conversation_id: The conversation identifier
            message: The message dictionary to send as JSON
            auto_close: Whether to automatically close the connection after sending notification

        Returns:
            bool: True if notification was sent successfully or queued, False otherwise
        """
        user_id = user_id.lower()
        logger.info(f"DEBUG NOTIFICATION: Instance ID: {self.instance_id}")
        logger.info(f"DEBUG NOTIFICATION: Active connections users: {list(self.active_connections.keys())}")
        logger.info(f"DEBUG NOTIFICATION: Attempting to send notification to user_id: '{user_id}', conversation_id: '{conversation_id}'")
        logger.info(f"DEBUG NOTIFICATION: Message type: {message.get('type')}")

        if user_id in self.active_connections:
            logger.info(f"DEBUG NOTIFICATION: User found. User's conversations: {list(self.active_connections[user_id].keys())}")
        else:
            logger.info(f"DEBUG NOTIFICATION: User '{user_id}' not found in active connections")

        # Check if connection exists locally (no retry needed with Redis fallback)
        if user_id in self.active_connections and conversation_id in self.active_connections[user_id]:
            logger.info("DEBUG NOTIFICATION: Connection found locally")
            try:
                websocket = self.active_connections[user_id][conversation_id]
                logger.info(f"DEBUG NOTIFICATION: WebSocket found for user {user_id}, conversation {conversation_id}")

                # Send the notification
                await websocket.send_json(message)
                logger.info(f"Notification sent to user {user_id}, conversation {conversation_id}")

                logger.info(f"DEBUG NOTIFICATION: Is auto close enabled? {auto_close}")

                # For response review notifications, send a closing message and close the connection
                if auto_close and message.get("type") == "response_quality_alert":
                    # Wait a brief moment to ensure the client processes the notification
                    await asyncio.sleep(1)

                    # Send closing notification
                    closing_message = {
                        "type": "connection_closing",
                        "reason": "notification_delivered",
                        "timestamp": datetime.now().isoformat(),
                        "message": "Review notification delivered. Connection will close in 3 seconds.",
                    }
                    logger.info(f"Sending closing-message to user {user_id}, conversation {conversation_id}")
                    logger.info(f"DEBUG: Closing-message content: {closing_message}")
                    await websocket.send_json(closing_message)
                    logger.info(f"Closing-message sent to user {user_id}, conversation {conversation_id}")  

                    # Wait a bit more for client to process
                    await asyncio.sleep(3)

                    # Close the connection gracefully
                    logger.info(f"Closing WebSocket connection for user {user_id}, conversation {conversation_id}")
                    await websocket.close(code=1000, reason="Notification delivered")
                    logger.info(f"WebSocket connection closed after notification delivery for user {user_id}, conversation {conversation_id}")

                    # Clean up from our tracking
                    self.disconnect(user_id, conversation_id)

                return True

            except Exception as e:
                logger.error(f"ERROR: Failed to send notification to user {user_id}, conversation {conversation_id}: {e}")
                # Clean up the broken connection
                self.disconnect(user_id, conversation_id)
                return False
        
        # Connection not found locally - store in Redis for heartbeat delivery
        logger.warning(
            f"WebSocket connection not found locally for user {user_id}, conversation {conversation_id}. "
            f"Storing notification in Redis for delivery during next heartbeat check."
        )
        
        # Determine TTL based on notification type
        message_type = message.get("type", "")
        if message_type == "response_quality_alert":
            ttl_seconds = 120  # 2 minutes for reflection notifications
            logger.info(f"Using 2-minute TTL for reflection notification")
        else:
            ttl_seconds = 300  # 5 minutes for other notifications
        
        redis_adaptor = self._get_redis_adaptor()
        if redis_adaptor:
            success = await redis_adaptor.store_pending_notification(
                user_id=user_id,
                conversation_id=conversation_id,
                notification_data=message,
                expiry_seconds=ttl_seconds
            )
            if success:
                logger.info(
                    f"Notification stored in Redis queue for user {user_id}, "
                    f"conversation {conversation_id} with {ttl_seconds}s TTL. Will be delivered on next heartbeat."
                )
                return True
            else:
                logger.error(f"Failed to store notification in Redis for user {user_id}, conversation {conversation_id}")
                return False
        else:
            logger.error("Redis adaptor not available. Cannot queue notification.")
            return False

    async def check_and_send_pending_notification(
        self,
        user_id: str,
        conversation_id: str
    ) -> bool:
        """
        Check Redis for pending notifications and send via local WebSocket if found.
        
        This method is called during heartbeat checks to deliver notifications that
        were queued by other pods when the WebSocket connection was not available locally.

        Args:
            user_id: The user's email or identifier
            conversation_id: The conversation identifier

        Returns:
            bool: True if a notification was found and sent, False otherwise
        """
        user_id = user_id.lower()
        
        # Check if we have a local WebSocket connection
        if user_id not in self.active_connections or conversation_id not in self.active_connections[user_id]:
            return False
        
        # Check Redis for pending notification
        redis_adaptor = self._get_redis_adaptor()
        if not redis_adaptor:
            return False
        
        try:
            # Get pending notification from Redis (will be deleted after read)
            pending_notification = await redis_adaptor.get_pending_notification(
                user_id=user_id,
                conversation_id=conversation_id,
                delete_after_read=True
            )
            
            if pending_notification:
                logger.info(
                    f"Found pending notification in Redis for user {user_id}, "
                    f"conversation {conversation_id}. Sending via local WebSocket."
                )
                
                # Send via local WebSocket connection
                websocket = self.active_connections[user_id][conversation_id]
                
                # Remove metadata added during storage
                notification_message = {
                    k: v for k, v in pending_notification.items()
                    if k not in ['stored_at', 'user_id', 'conversation_id']
                }
                
                await websocket.send_json(notification_message)
                logger.info(
                    f"Successfully delivered pending notification from Redis to user {user_id}, "
                    f"conversation {conversation_id}"
                )
                
                # Handle auto-close for response quality alerts
                if notification_message.get("type") == "response_quality_alert":
                    await asyncio.sleep(1)
                    
                    closing_message = {
                        "type": "connection_closing",
                        "reason": "notification_delivered",
                        "timestamp": datetime.now().isoformat(),
                        "message": "Review notification delivered. Connection will close in 3 seconds.",
                    }
                    await websocket.send_json(closing_message)
                    logger.info(f"Sent closing message to user {user_id}, conversation {conversation_id}")
                    
                    await asyncio.sleep(3)
                    await websocket.close(code=1000, reason="Notification delivered")
                    self.disconnect(user_id, conversation_id)
                    logger.info("Closed WebSocket after delivering queued notification")
                
                return True
            
            return False
            
        except Exception as e:
            logger.error(
                f"Error checking/sending pending notification for user {user_id}, "
                f"conversation {conversation_id}: {e}"
            )
            return False

    def get_user_connections(self, user_id: str) -> Dict[str, WebSocket]:
        """
        Get all active connections for a specific user.

        Args:
            user_id: The user's email or identifier

        Returns:
            Dict[str, WebSocket]: Dictionary of conversation_id -> websocket mappings
        """
        return self.active_connections.get(user_id, {})

    def get_connection_count(self) -> int:
        """
        Get the total number of active connections across all users.

        Returns:
            int: Total number of active WebSocket connections
        """
        total = 0
        for user_connections in self.active_connections.values():
            total += len(user_connections)
        return total

    def get_user_count(self) -> int:
        """
        Get the number of users with at least one active connection.

        Returns:
            int: Number of users with active connections
        """
        return len(self.active_connections)

    def is_connected(self, user_id: str, conversation_id: str) -> bool:
        """
        Check if a specific user/conversation has an active connection.

        Args:
            user_id: The user's email or identifier
            conversation_id: The conversation identifier

        Returns:
            bool: True if connection exists, False otherwise
        """
        return user_id in self.active_connections and conversation_id in self.active_connections[user_id]

    async def broadcast_to_user(self, user_id: str, message: dict) -> int:
        """
        Send a message to all active conversations for a specific user.

        Args:
            user_id: The user's email or identifier
            message: The message dictionary to send as JSON

        Returns:
            int: Number of successful broadcasts
        """
        if user_id not in self.active_connections:
            logger.debug(f"No active connections found for user {user_id}")
            return 0

        successful_sends = 0
        user_connections = self.active_connections[user_id].copy()  # Copy to avoid modification during iteration

        for conversation_id in user_connections:
            if await self.send_notification(user_id, conversation_id, message):
                successful_sends += 1

        logger.info(f"Broadcast to user {user_id}: {successful_sends}/{len(user_connections)} successful")
        return successful_sends

    def cleanup_user(self, user_id: str) -> int:
        """
        Remove all connections for a specific user.

        Args:
            user_id: The user's email or identifier

        Returns:
            int: Number of connections that were removed
        """
        if user_id not in self.active_connections:
            return 0

        connection_count = len(self.active_connections[user_id])
        del self.active_connections[user_id]

        logger.info(f"Cleaned up {connection_count} connections for user {user_id}")
        return connection_count


# Create a global instance for use throughout the application
connection_manager = ConnectionManager()
