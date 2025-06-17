from enum import Enum
from typing import List, Optional, Union

import pandas as pd

from app.models.chat_history import (MongoDBChatHistory, MongoDBMessage,
                                     PersistResponse, RedisMessage)
from app.utils.mongo_connector import (MongoAdapter, MongoCollections,
                                       QueryBuilder)
from app.utils.redis_connector import RedisAdaptor
from app.utils.timestamp import get_timestamp


class ChatHistoryManager:
    class Role(Enum):
        USER = "user"
        ASSISTANT = "assistant"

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
        self.logger.debug(
            f"Persist Chat History for {self.conversation_id}:{message.message_id}"
        )
        mongodb_adaptor = MongoAdapter(self.logger)

        # first check if there is a conversation with the same ID
        query_builder = QueryBuilder()
        query = query_builder.add_condition(
            "conversationId", "=", self.conversation_id
        ).build()
        projection = dict(messages=1, dateCreated=1)
        response = await mongodb_adaptor.execute_query(
            collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
            projection=projection,
            query=query,
        )
        self.logger.debug(
            f"Chat history retrieved for conversation: {self.conversation_id}"
        )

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
            )

            chat_history_dict = chat_obj.model_dump(by_alias=True)

            try:
                await mongodb_adaptor.insert_or_update_document(
                    collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                    document=chat_history_dict,
                    index_fields=[("conversationId", "asc")],
                )
            except Exception as e:
                self.logger.exception(
                    f"Exception occurred while persisting user's chat to DB: {str(e)}"
                )

            self.logger.debug(
                f"Conversation with conversationId: {self.conversation_id} saved in db."
            )
        else:
            self.logger.debug(
                f"Old Conversation exists with same conversationId: {self.conversation_id}"
            )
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

    async def persist(
        self,
        role: str,
        message_id: str,
        content: dict,
        schema_name: str
    ) -> PersistResponse:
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
            self.logger.info(f"Successfully persisted on MongoDB")

        except Exception as e:
            self.logger.error(f"Failed to persist MongoDB: {e}")

        try:
            # persist in Redis
            message = RedisMessage(
                role=role, content=f"{role}- {content} \n"
            ).model_dump()
            await self._persist_redis(message_id=message_id, message=message)
            response.persisted_on_redis = True
            self.logger.info(f"Successfully persisted on Redis")

        except Exception as e:
            self.logger.error(f"Failed to persist Redis: {e}")

        return response

    async def get_conversations(self, n_conversations: int):
        self.logger.debug(f"Fetching last {n_conversations} conversations for user: {self.userid}")

        mongodb_adaptor = MongoAdapter(self.logger)
        query_builder = QueryBuilder()

        # Build query to find all conversations for this user
        query = query_builder.add_condition("userId", "=", self.userid).build()

        projection = {"_id": 0, "messages": 0}  # Exclude the messages field

        try:
            results = await mongodb_adaptor.execute_query(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=query,
                projection=projection,
                sort=[("dateCreated", -1)], # Sort by newest created conversations
                limit=n_conversations,
            )
            self.logger.debug(f"Retrieved {len(results)} conversations for user.")
            return results

        except Exception as e:
            self.logger.exception(f"Error retrieving conversations: {e}")
            return []

    async def get_conversation_messages(self, n_messages):
        self.logger.debug(
            f"Fetching conversation {self.conversation_id} for user: {self.userid}"
        )

        mongodb_adaptor = MongoAdapter(self.logger)
        query_builder = QueryBuilder()

        # Build query to find the specific conversation for this user
        query = (
            query_builder.add_condition("userId", "=", self.userid)
            .add_condition("conversationId", "=", self.conversation_id)
            .build()
        )

        projection = {
            "_id": 0,  # Exclude the _id field
            "messages": {"$slice": -n_messages}  # Get the last n messages
        }

        try:
            results = await mongodb_adaptor.execute_query(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                projection=projection,
                query=query,
            )

            if not results:
                self.logger.debug(
                    f"No conversation found with id {self.conversation_id} for user {self.userid}"
                )
                return None  # or raise exception as you prefer

            self.logger.debug(
                f"Retrieved conversation {self.conversation_id} for user."
            )
            return results[0]  # Return single conversation dict, not a list

        except Exception as e:
            self.logger.exception(
                f"Error retrieving conversation {self.conversation_id}: {e}"
            )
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
