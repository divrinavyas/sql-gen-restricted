
from pydantic import BaseModel

"""TO BE USED WHEN WE HAVE EXCHANGE TOKEN SERVICE"""

# Token exchange models
class TokenExchangeRequest(BaseModel):
    """Request model for token exchange endpoint."""

    okta_token: str


class TokenExchangeResponse(BaseModel):
    """Response model for token exchange endpoint."""

    microsoft_token: str
