from datetime import datetime
from typing import List, Optional, Union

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
    content: dict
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