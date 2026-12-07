from dataclasses import dataclass

from app.services.admin import admin_enabled
from app.services.firebase import get_person, list_keys
from app.tools.base import ToolContext
from app.utils.text import clip, norm, same_subject

NOTE_ROLES = ("professor", "moderator", "captain")
ROLE_MANAGERS = ("professor", "captain")


class AccessError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Actor:
    uid: str
    name: str
    role: str
    subject: str


async def current_actor(ctx: ToolContext, roles: tuple[str, ...]) -> Actor:
    if not admin_enabled():
        raise AccessError("Saving changes is not available on this server right now.")
    if not ctx.uid:
        raise AccessError("Your account could not be verified. Ask the user to sign in again.")
    person = await get_person(ctx.uid, fresh=True)
    if not person:
        raise AccessError("No profile was found for this account.")
    role = norm(person.get("role"))
    if role not in roles:
        raise AccessError("Only professors, captains and moderators can do this.")
    return Actor(
        uid=ctx.uid,
        name=clip(person.get("fullName"), 80),
        role=role,
        subject=clip(person.get("assignedSubject"), 60).strip(),
    )


async def own_subject_key(actor: Actor, requested: object = None) -> str:
    if not actor.subject:
        raise AccessError("No subject is assigned to your account. Ask an admin to set your assigned subject.")
    if requested and not same_subject(requested, actor.subject):
        raise AccessError(f"You can only manage notes of your own subject, {actor.subject}.")
    keys = await list_keys("units")
    for key in keys:
        if same_subject(key, actor.subject):
            return key
    raise AccessError(f"Your subject {actor.subject} has no notes section yet.")
