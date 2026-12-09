from app.tools import books, images, notes, people, school, summary, web
from app.tools.base import Handler

_MODULES = (school, notes, people, web, images, books, summary)

TOOL_DEFINITIONS: list[dict] = [d for m in _MODULES for d in m.DEFINITIONS]
HANDLERS: dict[str, Handler] = {name: fn for m in _MODULES for name, fn in m.HANDLERS.items()}