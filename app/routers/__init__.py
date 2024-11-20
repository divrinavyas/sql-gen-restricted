from typing import Optional
from fastapi import Header, HTTPException

async def get_user_email(x_user_email: Optional[str] = Header(None)):
    if x_user_email or x_user_email == "":
        return x_user_email
    raise HTTPException(status_code=401, detail="X-User-Email header is missing")


async def get_bearer_token(x_authorization_token: Optional[str] = Header(None)):
    x_authorization_token = (
        "" if x_authorization_token is None else x_authorization_token
    )
    if x_authorization_token or x_authorization_token == "":
        return x_authorization_token
    raise HTTPException(
        status_code=401, detail="x-authorization-token header is missing"
    )