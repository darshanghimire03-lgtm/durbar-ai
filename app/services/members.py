import logging
from typing import Any

from app.config import get_settings
from app.services.access import AccessError, Actor
from app.services.firebase import list_keys, search_people
from app.services.firestore import fs_update
from app.utils.text import norm, same_subject

logger = logging.getLogger(__name__)

MAX_MATCHES = 8
CHANGEABLE = ("student", "moderator")


def _card(u: dict) -> dict[str, Any]:
    return {
        "name": u.get("fullName") or None,
        "role": u.get("role") or None,
        "class": u.get("classLevel") or None,
        "section": u.get("section") or None,
        "subject": u.get("assignedSubject") or None,
    }


async def _subject_key(actor: Actor, subject: Any) -> str:
    keys = await list_keys("units")
    if actor.role == "professor":
        if not actor.subject:
            raise AccessError("No subject is assigned to your account.")
        if subject and not same_subject(subject, actor.subject):
            raise AccessError(f"You can only manage moderators of your own subject, {actor.subject}.")
        subject = actor.subject
    if not subject:
        raise AccessError("Tell me which subject.")
    for key in keys:
        if same_subject(key, subject):
            return key
    raise AccessError(f"Subject not found. Available subjects: {', '.join(keys)}.")


async def _target(actor: Actor, name: Any, class_level: Any, section: Any) -> dict:
    if not name or not str(name).strip():
        raise AccessError("Tell me the person's name.")
    people = await search_people(name=str(name).strip(), class_level=class_level, section=section, fresh=True)
    exact = [u for u in people if norm(u.get("fullName")) == norm(name)]
    people = exact or people
    if not people:
        raise AccessError("No person with that name was found.")

    changeable = [u for u in people if norm(u.get("role")) in CHANGEABLE and u.get("uid") != actor.uid]
    if not changeable:
        only = people[0]
        if only.get("uid") == actor.uid:
            raise AccessError("You cannot change your own role.")
        raise AccessError(f"{only.get('fullName')} is a {norm(only.get('role'))}, and that role cannot be changed here.")
    if len(changeable) > 1:
        raise AccessError(
            "Several people match: "
            + "; ".join(
                f"{c['name']} - {c['role']} - Class {c['class'] or '?'} {c['section'] or ''}".strip()
                for c in map(_card, changeable[:MAX_MATCHES])
            )
            + ". Ask which one, with class and section."
        )
    return changeable[0]


async def change_moderator(
    actor: Actor, name: Any, subject: Any, remove: bool, class_level: Any = None, section: Any = None
) -> dict[str, Any]:
    target = await _target(actor, name, class_level, section)
    current_role = norm(target.get("role"))
    current_subject = str(target.get("assignedSubject") or "").strip()
    people_path = get_settings().people_path.strip("/")

    if remove:
        if current_role != "moderator":
            raise AccessError(f"{target.get('fullName')} is not a moderator.")
        if actor.role == "professor" and not same_subject(current_subject, actor.subject):
            raise AccessError("You can only remove moderators of your own subject.")
        await fs_update(f"{people_path}/{target['uid']}", {("role",): "student", ("assignedSubject",): ""})
        logger.info("Role change by %s: %s moderator removed", actor.uid, target["uid"])
        return {"ok": True, "person": target.get("fullName"), "role": "student", "removed_from": current_subject}

    key = await _subject_key(actor, subject)
    if current_role == "moderator" and same_subject(current_subject, key):
        return {"ok": True, "unchanged": True, "person": target.get("fullName"), "role": "moderator", "subject": key}
    if current_role == "moderator" and actor.role != "captain":
        raise AccessError(f"{target.get('fullName')} already moderates {current_subject}. Only a captain can move them.")

    await fs_update(f"{people_path}/{target['uid']}", {("role",): "moderator", ("assignedSubject",): key})
    logger.info("Role change by %s: %s is now moderator of %s", actor.uid, target["uid"], key)
    return {"ok": True, "person": target.get("fullName"), "role": "moderator", "subject": key}
