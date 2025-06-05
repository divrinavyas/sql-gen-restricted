from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, model_validator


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
    terms: Optional[List[str]]
    intent: str
    dashboards: Optional[List[DashboardContent]]
    sentAt: datetime


class MongoDBChatHistory(BaseModel):
    conversationId: str
    userId: str
    chatTitle: Optional[str] = None
    messages: List[MongoDBMessage]
    dateCreated: datetime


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

class ConversationsResponse(BaseModel):
    conversations: List[Conversations]


# FETCH ALL MESSAGES IN CONVERSATION MODELS
class ConversationMessagesResponse(BaseModel):
    userId: str
    conversationId: str
    messages: List[MongoDBMessage]

class NotFoundResponse(BaseModel):
    error: str = "Not Found"
    message: str = "Resource not found"

class ErrorResponse(BaseModel):
    error: str = "Invalid request"
    message: str = "Error message"
