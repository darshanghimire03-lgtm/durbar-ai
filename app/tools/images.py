from typing import Any

from app.services.images import search_photos
from app.tools.base import ToolContext, ToolResult, definition
from app.tools.web import IMAGE_NOTICE, NOTICE

DEFINITIONS = [
    definition(
        "search_images",
        "Find real photos of a public figure, place, animal, plant, object, building, event or festival on "
        "Wikipedia and Wikimedia Commons. Use it when the user asks about something that can be pictured, or "
        "asks to see, show or send a photo, picture or image, and no Durbar tool already gave a photo for it. "
        "Returns checked image links.",
        {
            "query": {
                "type": "string",
                "description": "Name of the subject in English, e.g. Elon Musk, Mount Everest, Dashain festival",
            },
            "limit": {"type": "integer", "description": "Number of photos, 1-6, default 4"},
        },
        ["query"],
    )
]


async def search_images_tool(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    query = " ".join(str(args.get("query") or "").split())[:120]
    if not query:
        return ToolResult(data={"error": "query is required"})
    try:
        res = await search_photos(query, args.get("limit"))
    except Exception as exc:
        return ToolResult(data={"error": f"Photo search failed: {type(exc).__name__}"})
    if not res["images"]:
        return ToolResult(data={"notice": NOTICE, **res, "note": "No photo was found for this subject."})
    return ToolResult(
        data={"notice": f"{NOTICE} {IMAGE_NOTICE}", **res},
        images=[i["url"] for i in res["images"]],
    )


HANDLERS = {"search_images": search_images_tool}