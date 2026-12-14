from fastapi import APIRouter, HTTPException, status

from app.api.deps import AuthServiceDep
from app.schemas.auth import LoginRequest, SignupRequest, TokenResponse
from app.schemas.user import MyProfile
from app.services.auth_service import (
    MIN_AGE,
    AgeRequirementError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest, service: AuthServiceDep) -> TokenResponse:
    """Create an account and sign in right away."""
    try:
        user = await service.signup(body)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered") from None
    except AgeRequirementError:
        raise HTTPException(422, f"You must be at least {MIN_AGE} to sign up") from None
    token, expires_in = service.issue_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=MyProfile.from_user(user))


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, service: AuthServiceDep) -> TokenResponse:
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
