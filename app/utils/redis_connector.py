import json
import uuid
from datetime import datetime
from typing import Dict, List, Optional

import redis.asyncio as redis
from redis import RedisError

from app.models.chat_history import RedisMessage
from app.utils.keyvault_secrets import get_settings

# class Message:
#     def __init__(self, role: str, content: str):
#         """
#         Represents a single message in a conversation.

#         Args:
#             role (str): The role of the message sender (e.g., "assistant", "user")
#             content (str): The content of the message
#         """
#         self.role = role
#         self.content = content

#     def to_dict(self) -> Dict[str, str]:
#         """Convert message to dictionary format."""
#         return {"role": self.role, "content": self.content}


class RedisAdaptor:
    def __init__(self, logger):
        setting = get_settings()
        access_key = setting.redis_access_key
        hostname = setting.redis_hostname
        port = setting.redis_port
        max_history = int(setting.redis_max_history_length)
        history_expiry = int(setting.redis_history_expiry)

        redis_url = f"rediss://:{access_key}@{hostname}:{port}"
        self.redis_conn = redis.from_url(
            redis_url,
            decode_responses=True,
            socket_timeout=500,
            socket_connect_timeout=500,
        )
        self.max_history_length = max_history
        self.history_expiry = history_expiry
        self.logger = logger
        self.logger.info(f"Redis Connection String: {self.redis_conn}")

    async def check_connection(self) -> bool:
        """Test if Redis connection is working."""
        try:
            await self.redis_conn.ping()
            return True
        except RedisError as e:
            self.logger.debug(f"Couldn't connect to redis. Reason {e}")
            return False

    async def create_conversation(
        self,
        initial_messages: Optional[List[Dict[str, str]]] = None,
        conversation_id: Optional[str] = None,
    ) -> str:
        """
        Create a new conversation with optional initial messages.

        Args:
            initial_messages: Initial conversation messages
            conversation_id: Custom conversation ID (generates if not provided)

        Returns:
            str: Unique conversation ID

        Raises:
            RedisError: If Redis operation fails
        """
        try:
            conv_id = conversation_id or str(uuid.uuid4())
            key = f"conversation:{conv_id}:messages"

            if initial_messages:
                timestamped_messages = [
                    {
                        **msg,
                        "timestamp": datetime.now().isoformat(),
                        "message_id": str(uuid.uuid4()),
                    }
                    for msg in initial_messages
                ]

                # Store messages and set expiry in a pipeline
                async with self.redis_conn.pipeline() as pipe:
                    await pipe.rpush(
                        key, *[json.dumps(msg) for msg in timestamped_messages]
                    )
                    await pipe.expire(key, self.history_expiry)
                    await pipe.execute()

            return conv_id

        except RedisError as e:
            raise RedisError(f"Failed to create conversation: {str(e)}")

    async def add_message(
        self, conversation_id: str, message_id: str, message: Dict[str, str]
    ) -> None:
        """
        Add a message to an existing conversation.

        Args:
            conversation_id: Unique conversation ID
            message_id: Unique message ID
            message: Message to add

        Raises:
            RedisError: If Redis operation fails
        """
        try:
            key = f"conversation:{conversation_id}:messages"

            timestamped_message = {
                **message,
                "timestamp": datetime.now().isoformat(),
                "message_id": message_id,
            }

            # Use pipeline for atomic operations
            async with self.redis_conn.pipeline() as pipe:
                await pipe.rpush(key, json.dumps(timestamped_message))
                await pipe.ltrim(key, -self.max_history_length, -1)
                await pipe.expire(key, self.history_expiry)
                await pipe.execute()

        except RedisError as e:
            raise RedisError(f"Failed to add message: {str(e)}")

    async def get_conversation_history(
        self, conversation_id: str, limit: Optional[int] = None
    ) -> List[Dict[str, str]]:
        """
        Retrieve conversation history.

        Args:
            conversation_id: Unique conversation ID
            limit: Number of recent messages to retrieve

        Returns:
            List of conversation messages

        Raises:
            RedisError: If Redis operation fails
        """
        try:
            key = f"conversation:{conversation_id}:messages"
            start_idx = 0 if limit is None else -limit

            raw_messages = await self.redis_conn.lrange(key, start_idx, -1)
            return [json.loads(msg) for msg in raw_messages]

        except RedisError as e:
            raise RedisError(f"Failed to get conversation history: {str(e)}")

    async def get_conversation_message_objects(
        self, conversation_id: str
    ) -> List[RedisMessage]:
        """
        Retrieve conversation messages formatted as Message objects.

        Args:
            conversation_id: The unique conversation ID.

        Returns:
            List[Message]: List of Message objects.
        """
        try:
            messages = await self.get_conversation_history(conversation_id)
            return (
                [
                    RedisMessage(role=msg["role"], content=msg["content"]).__dict__
                    for msg in messages
                ]
                if messages
                else []
            )

        except RedisError as e:
            raise RedisError(f"Failed to get message objects: {str(e)}")

    async def delete_conversation(self, conversation_id: str) -> None:
        """
        Delete a conversation from Redis.

        Args:
            conversation_id: Unique conversation ID to delete

        Raises:
            RedisError: If Redis operation fails
        """
        try:
            await self.redis_conn.delete(f"conversation:{conversation_id}:messages")
        except RedisError as e:
            raise RedisError(f"Failed to delete conversation: {str(e)}")

    async def close(self):
        """Close Redis connection."""
        await self.redis_conn.close()
