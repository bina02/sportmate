import asyncio
from datetime import date

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.domain.handles import random_handle
from app.models import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import PasswordAccountData

MIN_AGE = 13


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    """Wrong email or wrong password. Deliberately does not say which."""


class AgeRequirementError(Exception):
    pass


def age_on(birth_date: date, today: date) -> int:
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


def normalize_email(email: str) -> str:
    # Emails are compared case-insensitively, so store one canonical form.
    return email.strip().lower()


class AuthService:
    def __init__(self, session: AsyncSession, users: UserRepository) -> None:
        self._session = session
        self._users = users

    async def create_password_account(
        self, data: PasswordAccountData, *, today: date | None = None
    ) -> User:
        """Not reachable from the API: new users sign up with LINE or Google. Used by
        tests and the local demo data."""
        if age_on(data.birth_date, today or date.today()) < MIN_AGE:
            raise AgeRequirementError(MIN_AGE)

        user = User(
            email=normalize_email(data.email),
            # Argon2 takes tens of ms of CPU: off the event loop.
            password_hash=await asyncio.to_thread(hash_password, data.password),
            nickname=data.nickname.strip(),
            handle=data.handle or random_handle(),
            birth_date=data.birth_date,
            home_area=data.home_area,
            sports=[],
            photos=[],
        )
        self._users.add(user)
        try:
            # No "does this email exist?" pre-check: two signups racing with the same
            # email would both pass it. The unique constraint is the single source of truth.
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            raise EmailAlreadyRegisteredError from None
        return user

    async def authenticate(self, email: str, password: str) -> User:
        """Email + password login, kept for accounts made before LINE/Google-only
        sign-up so they can still get in and link a provider."""
        user = await self._users.get_by_email(normalize_email(email))
        # Argon2 takes tens of ms of CPU and memory: off the event loop, so a burst of
        # logins does not stall every other request of this process.
        password_ok = await asyncio.to_thread(
            verify_password, password, user.password_hash if user else None
        )
        if user is None or not password_ok:
            raise InvalidCredentialsError
        return await self._users.load_profile(user)  # the response shows the profile

    @staticmethod
    def issue_token(user: User) -> tuple[str, int]:
        return create_access_token(user.id)
