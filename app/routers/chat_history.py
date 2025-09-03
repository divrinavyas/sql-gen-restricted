import time
import traceback
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.models.chat_history import (
    BulkActionResponse,
    BulkDeleteRequest,
    ConversationActionResponse,
    ConversationMessagesResponse,
    ConversationsResponse,
    ErrorResponse,
    NotFoundResponse,
    PinConversationRequest,
)
from app.routers import get_bearer_token, get_user_email
from app.services.chat_history import ChatHistoryManager
from app.utils.logger import get_logger, user_context

router = APIRouter()


@router.get(
    "/api/v2/conversations",
    response_model=ConversationsResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def get_conversations(
    n_conversations: int = Query(default=30, ge=1, description="Number of recent conversations to return"),
    days_limit: int = Query(default=60, ge=1, le=365, description="Number of days back to fetch conversations from current date"),
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    user_context.set(userid)
    logger.info(f"Fetching conversations for user: {userid} (last {days_limit} days, max {n_conversations} conversations)")

    try:
        # Calculate the cutoff date for filtering conversations
        cutoff_date = datetime.now() - timedelta(days=days_limit)

        chat_history = ChatHistoryManager(
            userid=userid,
            logger=logger,
        )
        conversations = await chat_history.get_conversations(n_conversations=n_conversations, cutoff_date=cutoff_date)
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
    logger.info(f"Fetching messages for conversation_id: {conversation_id}")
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

        # Ensure all required fields are present for backward compatibility
        if "userId" not in response:
            response["userId"] = userid
        if "conversationId" not in response:
            response["conversationId"] = conversation_id
        if "is_pinned" not in response:
            response["is_pinned"] = False
        if "chatTitle" not in response:
            response["chatTitle"] = ""

        return ConversationMessagesResponse(**response)

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Unexpected error occurred: {e}")
        logger.debug(traceback.format_exc())
        raise HTTPException(status_code=400, detail="Failed to fetch conversations.")


@router.patch(
    "/api/v2/conversations/{conversation_id}/pin",
    response_model=ConversationActionResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def pin_conversation(
    conversation_id: str,
    request: PinConversationRequest,
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    user_context.set(userid)

    action = "pinning" if request.pin else "unpinning"
    logger.info(f"Request to {action} conversation {conversation_id} for user: {userid}")

    try:
        chat_history = ChatHistoryManager(
            userid=userid,
            logger=logger,
        )

        success = await chat_history.pin_conversation(conversation_id, request.pin)

        if not success:
            raise HTTPException(status_code=404, detail=f"Conversation {conversation_id} not found or already deleted.")

        duration = round(time.time() - start_time, 2)
        action_past = "pinned" if request.pin else "unpinned"
        logger.info(f"Successfully {action_past} conversation {conversation_id} in {duration}s")

        return ConversationActionResponse(success=True, conversation_id=conversation_id, message=f"Conversation successfully {action_past}.")

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Unexpected error occurred while {action} conversation: {e}")
        logger.debug(traceback.format_exc())
        raise HTTPException(status_code=400, detail=f"Failed to {action[:-4]} conversation.")


@router.delete(
    "/api/v2/conversations/{conversation_id}",
    response_model=ConversationActionResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def delete_conversation(
    conversation_id: str,
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    user_context.set(userid)
    logger.info(f"Request to delete conversation {conversation_id} for user: {userid}")

    try:
        chat_history = ChatHistoryManager(
            userid=userid,
            logger=logger,
        )

        success = await chat_history.delete_conversation(conversation_id)

        if not success:
            raise HTTPException(status_code=404, detail=f"Conversation {conversation_id} not found or already deleted.")

        duration = round(time.time() - start_time, 2)
        logger.info(f"Successfully deleted conversation {conversation_id} in {duration}s")

        return ConversationActionResponse(success=True, conversation_id=conversation_id, message="Conversation successfully deleted.")

    except HTTPException:
        raise

    except Exception as e:
        logger.error(f"Unexpected error occurred while deleting conversation: {e}")
        logger.debug(traceback.format_exc())
        raise HTTPException(status_code=400, detail="Failed to delete conversation.")


@router.delete(
    "/api/v2/conversations/bulk",
    response_model=BulkActionResponse,
    responses={400: {"model": ErrorResponse}},
)
async def bulk_delete_conversations(
    request: BulkDeleteRequest,
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    start_time = time.time()
    logger = get_logger()
    user_context.set(userid)
    logger.info(f"Request to bulk delete {len(request.conversation_ids)} conversations for user: {userid}")

    try:
        chat_history = ChatHistoryManager(
            userid=userid,
            logger=logger,
        )

        processed_count, failed_count, failed_conversation_ids = await chat_history.bulk_delete_conversations(request.conversation_ids)

        duration = round(time.time() - start_time, 2)
        logger.info(f"Bulk delete completed in {duration}s: {processed_count} successful, {failed_count} failed")

        return BulkActionResponse(
            success=failed_count == 0,
            processed_count=processed_count,
            failed_count=failed_count,
            failed_conversation_ids=failed_conversation_ids,
            message=f"Bulk delete completed: {processed_count} successful, {failed_count} failed.",
        )

    except Exception as e:
        logger.error(f"Unexpected error occurred during bulk delete: {e}")
        logger.debug(traceback.format_exc())
        raise HTTPException(status_code=400, detail="Failed to bulk delete conversations.")
