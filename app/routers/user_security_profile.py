import traceback

from fastapi import APIRouter, Depends, HTTPException

from app.models.query import ErrorResponse, NotFoundResponse
from app.routers import get_bearer_token, get_user_email
from app.services.user_security_profile import UserSecurityProfileService
from app.utils.logger import get_logger

router = APIRouter()


@router.get(
    "/api/v2/user-security-profile",
    responses={400: {"model": ErrorResponse}, 404: {"model": NotFoundResponse}},
)
async def get_user_security_profile(
    bearer_token: str = Depends(get_bearer_token),
    userid: str = Depends(get_user_email),
):
    """
    Retrieves user security profile information including geography and category access.

    Returns:
        dict: Dictionary containing geography and category information
    """
    logger = get_logger()

    try:
        logger.info(f"User security profile request initiated for user: {userid}")

        service = UserSecurityProfileService()
        response = await service.get_user_security_profile(
            bearer_token=bearer_token,
            user_id=userid,
            logger=logger
        )

        logger.info(f"User security profile retrieved successfully for user: {userid}")
        return response

    except Exception as e:
        # Log the error for debugging
        error_trace = traceback.format_exc()
        logger.error(f"Error in user security profile endpoint: {str(e)}")
        logger.error(f"Error trace: {error_trace}")

        # Return appropriate HTTP error
        raise HTTPException(
            status_code=500,
            detail="Internal server error occurred while retrieving user security profile"
        )
