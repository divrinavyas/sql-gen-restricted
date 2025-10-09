"""
Unit tests for WebSocket ConnectionManager.

This module tests the ConnectionManager class functionality including:
- Connection lifecycle management (connect/disconnect)
- Notification sending and broadcasting
- Connection status and counting
- Error handling and edge cases
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import WebSocket

from app.utils.websocket_manager import ConnectionManager


class TestConnectionManager:
    """Test suite for ConnectionManager class."""

    def setup_method(self):
        """Set up test fixtures before each test method."""
        self.manager = ConnectionManager()
        self.user_id = "test_user@example.com"
        self.conversation_id = "test_conversation_123"
        self.user_id_2 = "user2@example.com"
        self.conversation_id_2 = "conversation_456"

    @pytest.fixture
    def mock_websocket(self):
        """Create a mock WebSocket object for testing."""
        websocket = MagicMock(spec=WebSocket)
        websocket.accept = AsyncMock()
        websocket.send_json = AsyncMock()
        websocket.close = AsyncMock()
        return websocket

    @pytest.fixture
    def mock_websocket_2(self):
        """Create a second mock WebSocket object for testing."""
        websocket = MagicMock(spec=WebSocket)
        websocket.accept = AsyncMock()
        websocket.send_json = AsyncMock()
        websocket.close = AsyncMock()
        return websocket

    @pytest.mark.asyncio
    async def test_connect_success(self, mock_websocket):
        """Test successful WebSocket connection."""
        # Act
        result = await self.manager.connect(mock_websocket, self.user_id, self.conversation_id)

        # Assert
        assert result is True
        mock_websocket.accept.assert_called_once()
        assert self.user_id in self.manager.active_connections
        assert self.conversation_id in self.manager.active_connections[self.user_id]
        assert self.manager.active_connections[self.user_id][self.conversation_id] == mock_websocket

    @pytest.mark.asyncio
    async def test_connect_websocket_accept_failure(self, mock_websocket):
        """Test connection failure when WebSocket accept fails."""
        # Arrange
        mock_websocket.accept.side_effect = Exception("Connection failed")

        # Act
        result = await self.manager.connect(mock_websocket, self.user_id, self.conversation_id)

        # Assert
        assert result is False
        assert self.user_id not in self.manager.active_connections

    @pytest.mark.asyncio
    async def test_connect_multiple_conversations_same_user(self, mock_websocket, mock_websocket_2):
        """Test connecting multiple conversations for the same user."""
        # Act
        result1 = await self.manager.connect(mock_websocket, self.user_id, self.conversation_id)
        result2 = await self.manager.connect(mock_websocket_2, self.user_id, self.conversation_id_2)

        # Assert
        assert result1 is True
        assert result2 is True
        assert len(self.manager.active_connections[self.user_id]) == 2
        assert self.manager.active_connections[self.user_id][self.conversation_id] == mock_websocket
        assert self.manager.active_connections[self.user_id][self.conversation_id_2] == mock_websocket_2

    @pytest.mark.asyncio
    async def test_connect_multiple_users(self, mock_websocket, mock_websocket_2):
        """Test connecting different users."""
        # Act
        result1 = await self.manager.connect(mock_websocket, self.user_id, self.conversation_id)
        result2 = await self.manager.connect(mock_websocket_2, self.user_id_2, self.conversation_id_2)

        # Assert
        assert result1 is True
        assert result2 is True
        assert len(self.manager.active_connections) == 2
        assert self.user_id in self.manager.active_connections
        assert self.user_id_2 in self.manager.active_connections

    def test_disconnect_existing_connection(self, mock_websocket):
        """Test disconnecting an existing connection."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}

        # Act
        result = self.manager.disconnect(self.user_id, self.conversation_id)

        # Assert
        assert result is True
        assert self.user_id not in self.manager.active_connections

    def test_disconnect_multiple_conversations_same_user(self, mock_websocket, mock_websocket_2):
        """Test disconnecting one conversation when user has multiple."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket, self.conversation_id_2: mock_websocket_2}

        # Act
        result = self.manager.disconnect(self.user_id, self.conversation_id)

        # Assert
        assert result is True
        assert self.user_id in self.manager.active_connections
        assert self.conversation_id not in self.manager.active_connections[self.user_id]
        assert self.conversation_id_2 in self.manager.active_connections[self.user_id]

    def test_disconnect_nonexistent_user(self):
        """Test disconnecting a user that doesn't exist."""
        # Act
        result = self.manager.disconnect("nonexistent_user", self.conversation_id)

        # Assert
        assert result is False

    def test_disconnect_nonexistent_conversation(self, mock_websocket):
        """Test disconnecting a conversation that doesn't exist for the user."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}

        # Act
        result = self.manager.disconnect(self.user_id, "nonexistent_conversation")

        # Assert
        assert result is False
        assert self.conversation_id in self.manager.active_connections[self.user_id]

    def test_disconnect_exception_handling(self, mock_websocket):
        """Test disconnect method handles exceptions gracefully."""

        # Arrange - Create a faulty dictionary that raises an exception
        class FaultyDict(dict):
            def __delitem__(self, key):
                raise Exception("Delete failed")

        self.manager.active_connections = FaultyDict()
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}

        # Act
        result = self.manager.disconnect(self.user_id, self.conversation_id)

        # Assert
        assert result is False

    @pytest.mark.asyncio
    async def test_send_notification_success(self, mock_websocket):
        """Test successful notification sending."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}
        message = {"type": "test", "data": "test message"}

        # Act
        result = await self.manager.send_notification(self.user_id, self.conversation_id, message)

        # Assert
        assert result is True
        mock_websocket.send_json.assert_called_once_with(message)

    @pytest.mark.asyncio
    async def test_send_notification_no_connection(self):
        """Test sending notification when no connection exists."""
        # Arrange
        message = {"type": "test", "data": "test message"}

        # Act
        result = await self.manager.send_notification(self.user_id, self.conversation_id, message)

        # Assert
        assert result is False

    @pytest.mark.asyncio
    async def test_send_notification_websocket_failure(self, mock_websocket):
        """Test notification sending when WebSocket send fails."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}
        mock_websocket.send_json.side_effect = Exception("Send failed")
        message = {"type": "test", "data": "test message"}

        # Act
        result = await self.manager.send_notification(self.user_id, self.conversation_id, message)

        # Assert
        assert result is False
        # Should clean up the broken connection
        assert self.user_id not in self.manager.active_connections

    def test_get_user_connections_existing_user(self, mock_websocket, mock_websocket_2):
        """Test getting connections for an existing user."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket, self.conversation_id_2: mock_websocket_2}

        # Act
        connections = self.manager.get_user_connections(self.user_id)

        # Assert
        assert len(connections) == 2
        assert connections[self.conversation_id] == mock_websocket
        assert connections[self.conversation_id_2] == mock_websocket_2

    def test_get_user_connections_nonexistent_user(self):
        """Test getting connections for a user that doesn't exist."""
        # Act
        connections = self.manager.get_user_connections("nonexistent_user")

        # Assert
        assert connections == {}

    def test_get_connection_count_empty(self):
        """Test connection count when no connections exist."""
        # Act
        count = self.manager.get_connection_count()

        # Assert
        assert count == 0

    def test_get_connection_count_with_connections(self, mock_websocket, mock_websocket_2):
        """Test connection count with multiple connections."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket, self.conversation_id_2: mock_websocket_2}
        self.manager.active_connections[self.user_id_2] = {"conv1": mock_websocket}

        # Act
        count = self.manager.get_connection_count()

        # Assert
        assert count == 3

    def test_get_user_count_empty(self):
        """Test user count when no users are connected."""
        # Act
        count = self.manager.get_user_count()

        # Assert
        assert count == 0

    def test_get_user_count_with_users(self, mock_websocket):
        """Test user count with multiple users."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}
        self.manager.active_connections[self.user_id_2] = {self.conversation_id_2: mock_websocket}

        # Act
        count = self.manager.get_user_count()

        # Assert
        assert count == 2

    def test_is_connected_true(self, mock_websocket):
        """Test is_connected returns True for existing connection."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}

        # Act
        result = self.manager.is_connected(self.user_id, self.conversation_id)

        # Assert
        assert result is True

    def test_is_connected_false_no_user(self):
        """Test is_connected returns False when user doesn't exist."""
        # Act
        result = self.manager.is_connected(self.user_id, self.conversation_id)

        # Assert
        assert result is False

    def test_is_connected_false_no_conversation(self, mock_websocket):
        """Test is_connected returns False when conversation doesn't exist for user."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}

        # Act
        result = self.manager.is_connected(self.user_id, "nonexistent_conversation")

        # Assert
        assert result is False

    @pytest.mark.asyncio
    async def test_broadcast_to_user_success(self, mock_websocket, mock_websocket_2):
        """Test successful broadcast to all user's conversations."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket, self.conversation_id_2: mock_websocket_2}
        message = {"type": "broadcast", "data": "broadcast message"}

        # Act
        result = await self.manager.broadcast_to_user(self.user_id, message)

        # Assert
        assert result == 2
        mock_websocket.send_json.assert_called_once_with(message)
        mock_websocket_2.send_json.assert_called_once_with(message)

    @pytest.mark.asyncio
    async def test_broadcast_to_user_no_connections(self):
        """Test broadcast when user has no connections."""
        # Arrange
        message = {"type": "broadcast", "data": "broadcast message"}

        # Act
        result = await self.manager.broadcast_to_user(self.user_id, message)

        # Assert
        assert result == 0

    @pytest.mark.asyncio
    async def test_broadcast_to_user_partial_failure(self, mock_websocket, mock_websocket_2):
        """Test broadcast when some connections fail."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket, self.conversation_id_2: mock_websocket_2}
        mock_websocket.send_json.side_effect = Exception("Send failed")
        message = {"type": "broadcast", "data": "broadcast message"}

        # Act
        result = await self.manager.broadcast_to_user(self.user_id, message)

        # Assert
        assert result == 1  # Only one successful send
        mock_websocket.send_json.assert_called_once_with(message)
        mock_websocket_2.send_json.assert_called_once_with(message)

    def test_cleanup_user_existing_user(self, mock_websocket, mock_websocket_2):
        """Test cleanup for an existing user with multiple connections."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket, self.conversation_id_2: mock_websocket_2}

        # Act
        result = self.manager.cleanup_user(self.user_id)

        # Assert
        assert result == 2
        assert self.user_id not in self.manager.active_connections

    def test_cleanup_user_nonexistent_user(self):
        """Test cleanup for a user that doesn't exist."""
        # Act
        result = self.manager.cleanup_user("nonexistent_user")

        # Assert
        assert result == 0

    def test_cleanup_user_preserves_other_users(self, mock_websocket, mock_websocket_2):
        """Test that cleanup only affects the specified user."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}
        self.manager.active_connections[self.user_id_2] = {self.conversation_id_2: mock_websocket_2}

        # Act
        result = self.manager.cleanup_user(self.user_id)

        # Assert
        assert result == 1
        assert self.user_id not in self.manager.active_connections
        assert self.user_id_2 in self.manager.active_connections

    def test_connection_manager_initialization(self):
        """Test that ConnectionManager initializes with empty connections."""
        # Act
        new_manager = ConnectionManager()

        # Assert
        assert new_manager.active_connections == {}
        assert new_manager.get_connection_count() == 0
        assert new_manager.get_user_count() == 0

    @pytest.mark.asyncio
    async def test_edge_case_empty_message(self, mock_websocket):
        """Test sending empty message dictionary."""
        # Arrange
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}
        message = {}

        # Act
        result = await self.manager.send_notification(self.user_id, self.conversation_id, message)

        # Assert
        assert result is True
        mock_websocket.send_json.assert_called_once_with(message)

    def test_edge_case_special_characters_in_ids(self, mock_websocket):
        """Test handling IDs with special characters."""
        # Arrange
        special_user_id = "user+test@example.com"
        special_conv_id = "conv-123_test.session"
        self.manager.active_connections[special_user_id] = {special_conv_id: mock_websocket}

        # Act
        result = self.manager.is_connected(special_user_id, special_conv_id)
        disconnect_result = self.manager.disconnect(special_user_id, special_conv_id)

        # Assert
        assert result is True
        assert disconnect_result is True

    @pytest.mark.asyncio
    async def test_concurrent_operations_simulation(self, mock_websocket, mock_websocket_2):
        """Test that operations work correctly when called in sequence (simulating concurrency)."""
        # Arrange & Act - Simulate concurrent connects
        result1 = await self.manager.connect(mock_websocket, self.user_id, self.conversation_id)
        result2 = await self.manager.connect(mock_websocket_2, self.user_id, self.conversation_id_2)

        # Simulate concurrent notifications
        message = {"type": "test", "data": "concurrent test"}
        notify_result1 = await self.manager.send_notification(self.user_id, self.conversation_id, message)
        notify_result2 = await self.manager.send_notification(self.user_id, self.conversation_id_2, message)

        # Assert
        assert result1 is True
        assert result2 is True
        assert notify_result1 is True
        assert notify_result2 is True
        assert self.manager.get_connection_count() == 2

    def test_memory_cleanup_after_disconnect(self, mock_websocket):
        """Test that memory is properly cleaned up after disconnections."""
        # Arrange
        initial_connections = {}
        self.manager.active_connections = initial_connections

        # Act - Connect and then disconnect
        self.manager.active_connections[self.user_id] = {self.conversation_id: mock_websocket}
        self.manager.disconnect(self.user_id, self.conversation_id)

        # Assert
        assert self.manager.active_connections == {}
        assert self.manager.get_connection_count() == 0
        assert self.manager.get_user_count() == 0
