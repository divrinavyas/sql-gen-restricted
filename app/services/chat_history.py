from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel
from utils.mongo_connector import (MongoCollections, MongoDBDataProvider,
                                   QueryBuilder)
from utils.redis_connector import ConversationHistoryManager, Message

from app.utils.timestamp import get_timestamp


class DashboardContent(BaseModel):
    dashboardName: str
    dashboardDescription: str
    dashboardId: str
    workbookName: str = ""
    cockpitVersion: str = ""
    dashboardURL: str
    numViews: Optional[int] = None
    confidence_score: Optional[float] = None
    snapshotBlobURL: str = ""


class Message(BaseModel):
    message_id: str
    role: str
    content: str
    terms: Optional[List[str]]
    intent: str
    dashboards: Optional[List[DashboardContent]]
    sentAt: datetime


class ChatHistory(BaseModel):
    conversationId: str
    userId: str
    chatTitle: Optional[str] = None
    messages: List[Message]
    dateCreated: datetime


class ChatHistory:
    def __init__(self):
        pass

    async def persist_mongo():
        pass

    async def persist_redis():
        pass

    async def persist_chat_history(
        userid: str,
        conversation_id: str,
        message_id: str,
        chat_title: str,
        content: str,
        terms: List[str],
        intent: str,
        dashboards: List[dict],
        role: str,
        logger=None,
    ):
        logger.debug(f"Persist Chat History for {conversation_id}:{message_id}")
        mongo_db_provider = MongoDBDataProvider(logger)
        # 1. Create Message for the given conversation
        msg = Message(
            user_id=userid,
            conversation_id=conversation_id,
            message_id=message_id,
            chat_title=chat_title,
            content=content,
            terms=terms,
            intent=intent,
            dashboards=dashboards,
            role=role,
            sentAt=get_timestamp(string_format="string"),
        )

        # Check if the conversationId exists already
        response = await fetch(conversation_id=conversation_id, logger=logger)

        # ConversationId doesn't exist, create a new entry
        if response is None:
            messages: List[Message] = [msg]
            chat_obj = ChatHistory(
                conversationId=conversation_id,
                userId=userid,
                chatTitle=chat_title,
                messages=messages,
                dateCreated=get_timestamp(string_format="string"),
                dateModified=get_timestamp(string_format="string"),
            )

            chat_history_dict = chat_obj.model_dump(by_alias=True)

            try:
                await mongo_db_provider.insert_or_update_document(
                    collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                    document=chat_history_dict,
                    index_fields=[("conversationId", "asc")],
                )
            except Exception as e:
                logger.exception(
                    f"Exception occurred while persisting user's chat to DB: {str(e)}"
                )

            logger.debug(
                f"Conversation with conversationId: {conversation_id} saved in db."
            )
        else:
            logger.debug(
                f"Old Conversation exists with same conversationId: {conversation_id}"
            )
            prev_msg = response[0]["messages"]
            prev_msg.append(msg.model_dump(by_alias=True))

            update_query = {"conversationId": conversation_id}
            update_operation = {"$set": {"messages": prev_msg}}
            await mongo_db_provider.update_document(
                collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
                query=update_query,
                update=update_operation,
            )

    async def fetch(conversation_id: str, logger=None) -> Optional[ChatHistory]:
        """Fetch chat history based on the given conversation ID.

        :param logger: logger
        :param conversation_id: The ID of the conversation to retrieve.
        :type conversation_id: str
        :return: The chat history if found, otherwise `None`.
        :rtype: Optional[ChatHistory]
        """
        mongo_db_provider = MongoDBDataProvider(logger)
        query_builder = QueryBuilder()
        query = query_builder.add_condition("conversationId", "=", conversation_id).build()
        projection = {"conversationId", "messages", "CorrectDashboards"}
        response = await mongo_db_provider.execute_query(
            collection_name=MongoCollections.CHAT_HISTORY_COLLECTION.value,
            projection=projection,
            query=query,
        )
        logger.debug(f"Chat history retrieved for conversation: {conversation_id}")
        if response:
            logger.warning("Document Exists already.")
            return response
        else:
            return None
