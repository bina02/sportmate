"""ORM models. Importing this package registers every table on `Base.metadata`."""

from app.models.account_key import AccountKey
from app.models.base import Base
from app.models.game import Game, HostTransfer
from app.models.identity import UserIdentity
from app.models.messaging import (
    Conversation,
    ConversationLeave,
    ConversationMember,
    ConversationRead,
    Message,
)
from app.models.moderation import Report, Sanction
from app.models.municipality import Municipality
from app.models.notification import NotificationOutbox
from app.models.participation import (
    AttendanceConfirmation,
    Participation,
    SeatOffer,
    UrgentCall,
)
from app.models.push import PushSubscription
from app.models.social import Block, Friendship
from app.models.sport import Sport
from app.models.user import User, UserPhoto, UserSport
from app.models.venue import Venue

__all__ = [
    "AccountKey",
    "AttendanceConfirmation",
    "Base",
    "Block",
    "Conversation",
    "ConversationLeave",
    "ConversationMember",
    "ConversationRead",
    "Friendship",
    "Game",
    "HostTransfer",
    "Message",
    "Municipality",
    "NotificationOutbox",
    "Participation",
    "PushSubscription",
    "Report",
    "Sanction",
    "SeatOffer",
    "Sport",
    "UrgentCall",
    "User",
    "UserIdentity",
    "UserPhoto",
    "UserSport",
    "Venue",
]
