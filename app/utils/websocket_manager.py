"""
WebSocket Connection Manager for real-time notifications.

This module provides the ConnectionManager class for managing WebSocket connections
between clients and server, organized by user_id and conversation_id.
"""

import asyncio
from datetime import datetime
from typing import Dict

from fastapi import WebSocket

from app.utils.logger import get_logger

logger = get_logger()


class ConnectionManager:
    """
    Manages WebSocket connections for real-time notifications.

    Connections are stored hierarchically by user_id and conversation_id:
    active_connections[user_id][conversation_id] = websocket

    This allows sending notifications to specific user/conversation combinations.
    """

    def __init__(self):
        """Initialize the connection manager with empty connection storage."""
        # Store connections by user_id -> {conversation_id -> websocket}
        self.active_connections: Dict[str, Dict[str, WebSocket]] = {}
        # Unique instance ID to track which container/instance is handling connections
        self.instance_id = id(self)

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

        Args:
            user_id: The user's email or identifier
            conversation_id: The conversation identifier
            message: The message dictionary to send as JSON
            auto_close: Whether to automatically close the connection after sending notification

        Returns:
            bool: True if notification was sent successfully, False otherwise
        """
        user_id = user_id.lower()
        logger.info(f"DEBUG NOTIFICATION: Instance ID: {self.instance_id}")
        logger.info(f"DEBUG NOTIFICATION: Active connections users: {list(self.active_connections.keys())}")
        logger.info(f"DEBUG NOTIFICATION: Attempting to send notification to user_id: '{user_id}', conversation_id: '{conversation_id}'")
        logger.info(f"DEBUG NOTIFICATION: Current active connections: {list(self.active_connections.keys())}")
        logger.info(f"DEBUG NOTIFICATION: Details of active connections: {self.active_connections}")
        logger.info(f"DEBUG NOTIFICATION: Message to send: {message}")

        if user_id in self.active_connections:
            logger.info(f"DEBUG NOTIFICATION: User found. User's conversations: {list(self.active_connections[user_id].keys())}")
        else:
            logger.info(f"DEBUG NOTIFICATION: User '{user_id}' not found in active connections")

        # Retry logic: Check connection existence up to 4 times with 2-second waits
        max_retries = 4
        retry_delay = 2  # seconds
        
        for attempt in range(1, max_retries + 1):
            logger.info(f"DEBUG NOTIFICATION: Connection check attempt {attempt}/{max_retries} for user {user_id}, conversation {conversation_id}")
            
            if user_id in self.active_connections and conversation_id in self.active_connections[user_id]:
                logger.info(f"DEBUG NOTIFICATION: Connection found on attempt {attempt}")
                try:
                    websocket = self.active_connections[user_id][conversation_id]
                    logger.info(f"DEBUG NOTIFICATION: WebSocket found for user {user_id}, conversation {conversation_id}")

                    # Send the notification
                    await websocket.send_json(message)
                    logger.info(f"Notification sent to user {user_id}, conversation {conversation_id}")

                    logger.info(f"DEBUG NOTIFICATION: Is auto close enabled? {auto_close}")
                    logger.info(f"DEBUG NOTIFICATION: Message type: {message.get('type')}")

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
                    logger.info(f"ERROR: Failed to send notification to user {user_id}, conversation {conversation_id}: {e}")
                    # Clean up the broken connection
                    self.disconnect(user_id, conversation_id)
                    return False
            else:
                if attempt < max_retries:
                    logger.info(f"DEBUG NOTIFICATION: Connection not found on attempt {attempt}. Waiting {retry_delay} seconds before retry...")
                    await asyncio.sleep(retry_delay)
                else:
                    logger.info(f"DEBUG NOTIFICATION: Connection not found after {max_retries} attempts")
            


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
