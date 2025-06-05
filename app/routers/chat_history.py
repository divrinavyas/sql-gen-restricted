import asyncio
import time
import traceback

from fastapi import APIRouter, Depends, HTTPException, Query

from app.models.chat_history import (ConversationMessagesResponse,
                                     ConversationsResponse, ErrorResponse,
                                     NotFoundResponse)
from app.routers import get_bearer_token, get_user_email
from app.services.chat_history import ChatHistoryManager
from app.utils.logger import get_logger, transaction_context, user_context

router = APIRouter()

@router.get(
    "/api/v2/conversations",
    response_model=ConversationsResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def get_conversations(
    n_conversations: int = Query(default=20, ge=1, description="Number of recent conversations to return"),
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    user_context.set(userid)
    logger.info(f"Fetching conversations for user: {userid}")

    try:
        chat_history = ChatHistoryManager(
            userid=userid,
            logger=logger,
        )
        conversations = await chat_history.get_conversations(n_conversations=n_conversations)
        if not conversations:
            raise HTTPException(status_code=404, detail="No conversations found.")
        
        duration = round(time.time() - start_time, 2)
        logger.info(f"Fetched {len(conversations)} conversations in {duration}s")

        return ConversationsResponse(conversations=conversations)

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Unexpected error occurred: {e}")
        logger.debug(traceback.format_exc())
        raise HTTPException(status_code=400, detail="Failed to fetch conversations.")


@router.get(
    "/api/v2/conversations/{conversation_id}/messages",
    response_model=ConversationMessagesResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def get_conversation_messages(
    conversation_id: str,
    n_messages: int = Query(default=30, ge=1, description="Number of recent messages to return"),
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    user_context.set(userid)
    logger.info(f"Fetching messages for conversation_id : {conversation_id}")
    message = "The server has encountered an issue. Please try again after some time or rephrase the query."
    try:
        chat_history = ChatHistoryManager(
            userid=userid,
            conversation_id=conversation_id,
            chat_title="",
            logger=logger,
        )

        response = await chat_history.get_conversation_messages(n_messages=n_messages)

        if not response:
            raise HTTPException(status_code=404, detail="No conversations found.")

        duration = round(time.time() - start_time, 2)
        logger.info(f"Fetched messages in {duration}s")

        return response

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Unexpected error occurred: {e}")
        logger.debug(traceback.format_exc())
        raise HTTPException(status_code=400, detail="Failed to fetch conversations.")