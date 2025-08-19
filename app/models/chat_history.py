from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel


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


class MongoDBMessage(BaseModel):
    message_id: str
    role: str
    content: Dict
    schema_name: Optional[str]
    sentAt: datetime


class MongoDBChatHistory(BaseModel):
    conversationId: str
    userId: str
    chatTitle: Optional[str] = None
    messages: List[MongoDBMessage]
    dateCreated: datetime
    is_pinned: bool = False
    is_deleted: bool = False


class RedisMessage(BaseModel):
    role: str
    content: str


class PersistResponse(BaseModel):
    persisted_on_mongo: bool
    persisted_on_redis: bool
    conversation_start_time: Optional[datetime] = None


# LIST CONVERSATIONS MODELS
class ConversationsRequest(BaseModel):
    conversationId: str


class Conversations(BaseModel):
    conversationId: str
    userId: str
    chatTitle: str
    dateCreated: datetime
    is_pinned: bool = False
    is_deleted: bool = False


class ConversationsResponse(BaseModel):
    conversations: List[Conversations]


# FETCH ALL MESSAGES IN CONVERSATION MODELS
class ConversationMessagesResponse(BaseModel):
    userId: str
    conversationId: str
    messages: List[MongoDBMessage]
    is_pinned: bool = False
    chatTitle: str = ""


class NotFoundResponse(BaseModel):
    error: str = "Not Found"
    message: str = "Resource not found"


class ErrorResponse(BaseModel):
    error: str = "Invalid request"
    message: str = "Error message"


# PIN AND DELETE CONVERSATION MODELS
class PinConversationRequest(BaseModel):
    conversation_id: str
    pin: bool = True


class DeleteConversationRequest(BaseModel):
    conversation_id: str


class ConversationActionResponse(BaseModel):
    success: bool
    conversation_id: str
    message: str


class BulkDeleteRequest(BaseModel):
    conversation_ids: List[str]


class BulkActionResponse(BaseModel):
    success: bool
    processed_count: int
    failed_count: int
    failed_conversation_ids: List[str] = []
    message: str
