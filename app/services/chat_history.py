from datetime import datetime
from enum import Enum
from typing import List, Optional

import pandas as pd

from app.models.chat_history import MongoDBChatHistory, MongoDBMessage, PersistResponse, RedisMessage
from app.utils.mongo_connector import MongoAdapter, MongoCollections, QueryBuilder
from app.utils.redis_connector import RedisAdaptor
from app.utils.timestamp import get_timestamp


class ChatHistoryManager:
    class Role(Enum):
        USER = "user"
        ASSISTANT = "assistant"
        REFLECTIONS = "reflections"

    def __init__(
        self,
        userid: str,
        logger,
        conversation_id: str = "",
        chat_title: str = "",
    ):
        self.userid = userid
        self.conversation_id = conversation_id
        self.chat_title = chat_title
        self.logger = logger

    async def _persist_mongo(self, message: MongoDBMessage):
        self.logger.debug(f"Persist Chat History for {self.conversation_id}:{message.message_id}")
        mongodb_adaptor = MongoAdapter(self.logger)

        # first check if there is a conversation with the same ID
        query_builder = QueryBuilder()
        query = query_builder.add_condition("conversationId", "=", self.conversation_id).build()
        projection = dict(messages=1, dateCreated=1)
        response = await mongodb_adaptor.execute_query(
            collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
            projection=projection,
            query=query,
        )
        self.logger.debug(f"Chat history retrieved for conversation: {self.conversation_id}")

        conversation_start_time = None

        # if the convesation does not exist
        if not response:
            self.logger.warning("The document does not exist.")
            messages: List[MongoDBMessage] = [message]

            conversation_start_time = get_timestamp()

            chat_obj = MongoDBChatHistory(
                conversationId=self.conversation_id,
                userId=self.userid,
                chatTitle=self.chat_title,
                messages=messages,
                dateCreated=conversation_start_time,
                is_pinned=False,
                is_deleted=False,
            )

            chat_history_dict = chat_obj.model_dump(by_alias=True)

            try:
                await mongodb_adaptor.insert_or_update_document(
                    collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                    document=chat_history_dict,
                    index_fields=[("conversationId", "asc")],
                )
            except Exception as e:
                self.logger.exception(f"Exception occurred while persisting user's chat to DB: {str(e)}")

            self.logger.debug(f"Conversation with conversationId: {self.conversation_id} saved in db.")
        else:
            self.logger.debug(f"Old Conversation exists with same conversationId: {self.conversation_id}")
            conversation_start_time = response[0]["dateCreated"]
            prev_msg = response[0]["messages"]
            prev_msg.append(message.model_dump(by_alias=True))

            update_query = {"conversationId": self.conversation_id}
            update_operation = {"$set": {"messages": prev_msg}}
            await mongodb_adaptor.update_document(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=update_query,
                update=update_operation,
            )

        return conversation_start_time

    async def _persist_redis(self, message_id: str, message: dict[str, str]):
        redis_adaptor = RedisAdaptor(logger=self.logger)
        await redis_adaptor.add_message(
            conversation_id=self.conversation_id,
            message_id=message_id,
            message=message,
        )

    async def persist(self, role: str, message_id: str, content: dict, schema_name: str) -> PersistResponse:
        if isinstance(role, str):
            role = self.Role(role).value

        response = PersistResponse(persisted_on_mongo=False, persisted_on_redis=False)

        try:
            # persist in MongoDB
            message = MongoDBMessage(
                user_id=self.userid,
                conversation_id=self.conversation_id,
                message_id=message_id,
                chat_title=self.chat_title,
                content=content,
                schema_name=schema_name,
                role=role,
                sentAt=get_timestamp(string_format="string"),
            )
            conversation_start_time = await self._persist_mongo(message=message)
            response.persisted_on_mongo = True
            response.conversation_start_time = conversation_start_time
            self.logger.info("Successfully persisted on MongoDB")

        except Exception as e:
            self.logger.error(f"Failed to persist MongoDB: {e}")

        try:
            # persist in Redis
            message = RedisMessage(role=role, content=f"{role}- {content} \n").model_dump()
            await self._persist_redis(message_id=message_id, message=message)
            response.persisted_on_redis = True
            self.logger.info("Successfully persisted on Redis")

        except Exception as e:
            self.logger.error(f"Failed to persist Redis: {e}")

        return response

    async def get_conversations(self, n_conversations: int, cutoff_date: Optional[datetime] = None):
        self.logger.debug(f"Fetching last {n_conversations} conversations for user: {self.userid}")
        if cutoff_date:
            self.logger.debug(f"Filtering conversations from: {cutoff_date}")

        mongodb_adaptor = MongoAdapter(self.logger)
        query_builder = QueryBuilder()

        # Build query to find all non-deleted conversations for this user
        query = query_builder.add_condition("userId", "=", self.userid).add_condition("is_deleted", "!=", True)

        # Add date filtering if cutoff_date is provided
        if cutoff_date:
            query = query.add_condition("dateCreated", ">=", cutoff_date)

        query = query.build()

        projection = {"_id": 0, "messages": 0}  # Exclude the messages field

        try:
            results = await mongodb_adaptor.execute_query(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=query,
                projection=projection,
                sort=[("is_pinned", -1), ("dateCreated", -1)],  # Sort by pinned first, then newest
                limit=n_conversations,
            )
            self.logger.debug(f"Retrieved {len(results)} conversations for user.")
            return results

        except Exception as e:
            self.logger.exception(f"Error retrieving conversations: {e}")
            return []

    async def get_conversation_messages(self, n_messages):
        self.logger.debug(f"Fetching conversation {self.conversation_id} for user: {self.userid}")

        mongodb_adaptor = MongoAdapter(self.logger)
        query_builder = QueryBuilder()

        # Build query to find the specific conversation for this user
        query = query_builder.add_condition("userId", "=", self.userid).add_condition("conversationId", "=", self.conversation_id).build()

        projection = {
            "_id": 0,  # Exclude the _id field
            "userId": 1,  # Include user ID
            "conversationId": 1,  # Include conversation ID
            "chatTitle": 1,  # Include chat title
            "is_pinned": 1,  # Include pin status
            "messages": {"$slice": -n_messages},  # Get the last n messages
        }

        try:
            results = await mongodb_adaptor.execute_query(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                projection=projection,
                query=query,
            )

            if not results:
                self.logger.debug(f"No conversation found with id {self.conversation_id} for user {self.userid}")
                return None  # or raise exception as you prefer

            self.logger.debug(f"Retrieved conversation {self.conversation_id} for user.")
            return results[0]  # Return single conversation dict, not a list

        except Exception as e:
            self.logger.exception(f"Error retrieving conversation {self.conversation_id}: {e}")
            return None

    def serialize_group_info(self, groups_info):
        for group in groups_info:
            for query in group.get("queries", []):
                if isinstance(query.get("response"), pd.DataFrame):
                    query["response"] = query["response"].to_dict(orient="records")
        return groups_info

    def deserialize_group_info(self, groups_info):
        for group in groups_info:
            for query in group.get("queries", []):
                response = query.get("response")
                if isinstance(response, list) and response and isinstance(response[0], dict):
                    try:
                        query["response"] = pd.DataFrame(response)
                    except Exception:
                        pass  # Fallback: keep as-is if not a valid structure
        return groups_info

    async def pin_conversation(self, conversation_id: str, pin: bool = True) -> bool:
        """
        Pin or unpin a conversation for the user.

        Args:
            conversation_id (str): The conversation ID to pin/unpin
            pin (bool): True to pin, False to unpin

        Returns:
            bool: True if operation was successful, False otherwise
        """
        self.logger.debug(f"{'Pinning' if pin else 'Unpinning'} conversation {conversation_id} for user: {self.userid}")

        mongodb_adaptor = MongoAdapter(self.logger)
        query_builder = QueryBuilder()

        # Build query to find the specific conversation for this user
        query = (
            query_builder.add_condition("userId", "=", self.userid)
            .add_condition("conversationId", "=", conversation_id)
            .add_condition("is_deleted", "!=", True)  # Don't allow pinning deleted conversations
            .build()
        )

        try:
            # First check if conversation exists and is not deleted
            existing_conv = await mongodb_adaptor.execute_query(collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value, query=query, projection={"_id": 1}, limit=1)

            if not existing_conv:
                self.logger.warning(f"Conversation {conversation_id} not found or is deleted for user {self.userid}")
                return False

            # Update the conversation's pin status
            update_query = {"userId": self.userid, "conversationId": conversation_id, "is_deleted": {"$ne": True}}
            update_operation = {"$set": {"is_pinned": pin}}

            await mongodb_adaptor.update_document(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=update_query,
                update=update_operation,
            )

            self.logger.info(f"Successfully {'pinned' if pin else 'unpinned'} conversation {conversation_id}")
            return True

        except Exception as e:
            self.logger.exception(f"Error {'pinning' if pin else 'unpinning'} conversation {conversation_id}: {e}")
            return False

    async def delete_conversation(self, conversation_id: str) -> bool:
        """
        Soft delete a conversation for the user by marking it as deleted.

        Args:
            conversation_id (str): The conversation ID to delete

        Returns:
            bool: True if operation was successful, False otherwise
        """
        self.logger.debug(f"Deleting conversation {conversation_id} for user: {self.userid}")

        mongodb_adaptor = MongoAdapter(self.logger)
        query_builder = QueryBuilder()

        # Build query to find the specific conversation for this user
        query = (
            query_builder.add_condition("userId", "=", self.userid)
            .add_condition("conversationId", "=", conversation_id)
            .add_condition("is_deleted", "!=", True)  # Only delete non-deleted conversations
            .build()
        )

        try:
            # First check if conversation exists and is not already deleted
            existing_conv = await mongodb_adaptor.execute_query(collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value, query=query, projection={"_id": 1}, limit=1)

            if not existing_conv:
                self.logger.warning(f"Conversation {conversation_id} not found or already deleted for user {self.userid}")
                return False

            # Soft delete the conversation by marking it as deleted and unpinning it
            update_query = {"userId": self.userid, "conversationId": conversation_id, "is_deleted": {"$ne": True}}
            update_operation = {"$set": {"is_deleted": True, "is_pinned": False}}

            await mongodb_adaptor.update_document(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=update_query,
                update=update_operation,
            )

            self.logger.info(f"Successfully deleted conversation {conversation_id}")
            return True

        except Exception as e:
            self.logger.exception(f"Error deleting conversation {conversation_id}: {e}")
            return False

    async def bulk_delete_conversations(self, conversation_ids: List[str]) -> tuple[int, int, List[str]]:
        """
        Bulk delete multiple conversations for the user.

        Args:
            conversation_ids (List[str]): List of conversation IDs to delete

        Returns:
            tuple: (processed_count, failed_count, failed_conversation_ids)
        """
        self.logger.debug(f"Bulk deleting {len(conversation_ids)} conversations for user: {self.userid}")

        processed_count = 0
        failed_count = 0
        failed_conversation_ids = []

        for conversation_id in conversation_ids:
            try:
                success = await self.delete_conversation(conversation_id)
                if success:
                    processed_count += 1
                else:
                    failed_count += 1
                    failed_conversation_ids.append(conversation_id)
            except Exception as e:
                self.logger.error(f"Error deleting conversation {conversation_id}: {e}")
                failed_count += 1
                failed_conversation_ids.append(conversation_id)

        self.logger.info(f"Bulk delete completed: {processed_count} successful, {failed_count} failed")
        return processed_count, failed_count, failed_conversation_ids
