from fastapi import APIRouter, HTTPException, status

from app.api.deps import AuthServiceDep
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import MyProfile
from app.services.auth_service import InvalidCredentialsError

router = APIRouter(prefix="/auth", tags=["auth"])

# There is no email sign-up: new accounts are made with LINE or Google (oauth.py).


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, service: AuthServiceDep) -> TokenResponse:
    """Email + password, for accounts made before sign-up became LINE/Google only."""
    try:
        user = await service.authenticate(body.email, body.password)
    except InvalidCredentialsError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    token, expires_in = service.issue_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=MyProfile.from_user(user))
