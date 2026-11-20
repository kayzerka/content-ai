
"""Prepare platform-specific CRM content. No sending."""

CHANNEL_RULES = {
    "instagram": {
        "direct": {
            "max_chars": 1000,
            "style": "short, conversational, personal",
        },
        "post": {
            "max_chars": 2200,
            "style": "clear hook, short paragraphs, CTA",
        },
        "reels": {
            "max_chars": 2200,
            "style": "strong opening, concise caption, CTA",
        },
        "stories": {
            "max_chars": 500,
            "style": "very short, one message, interaction",
        },
    },
    "telegram": {
        "chat": {
            "max_chars": 4096,
            "style": "personal, clear, structured",
        },
        "channel_post": {
            "max_chars": 4096,
            "style": "readable paragraphs, useful content",
        },
    },
    "facebook": {
        "messenger": {
            "max_chars": 1000,
            "style": "personal and conversational",
        },
        "page_post": {
            "max_chars": 5000,
            "style": "context, value, engagement",
        },
    },
    "youtube": {
        "comment_reply": {
            "max_chars": 1000,
            "style": "direct, relevant to original comment",
        },
        "video_description": {
            "max_chars": 5000,
            "style": "description, context, useful links",
        },
        "shorts_description": {
            "max_chars": 5000,
            "style": "short hook, concise description",
        },
    },
}

def prepare_content(platform, content_type, text):
    if platform not in CHANNEL_RULES:
        raise ValueError("Unsupported platform")

    rules = CHANNEL_RULES[platform]

    if content_type not in rules:
        raise ValueError("Unsupported content type")

    if not isinstance(text, str) or not text.strip():
        raise ValueError("Content is empty")

    text = text.strip()
    rule = rules[content_type]

    if len(text) > rule["max_chars"]:
        raise ValueError(
            "Content exceeds configured editorial limit"
        )

    return {
        "platform": platform,
        "content_type": content_type,
        "text": text,
        "character_count": len(text),
        "editorial_style": rule["style"],
        "status": "DRAFT",
        "requires_approval": True,
        "automatic_publish_allowed": False,
    }
