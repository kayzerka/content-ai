"""Read-only marketing integration readiness: configuration presence is not live verification."""
import os
import importlib.util
from fastapi import Depends

def enabled(key):
    return os.getenv(key, "0") == "1"

def present(key):
    return bool(os.getenv(key, "").strip())

def status():
    from marketing_studio_cards_v1 import public_base
    studio_public_ready = bool(public_base())
    pillow_available = importlib.util.find_spec("PIL") is not None
    worker = enabled("MARKETING_WORKER_ENABLED")
    live = enabled("MARKETING_PUBLICATION_LIVE_ENABLED")
    instagram = present("IG_USER_ID") and present("IG_ACCESS_TOKEN")
    facebook = present("FB_PAGE_ID") and (
        present("FB_PAGE_TOKEN_V2") or present("FB_PAGE_ACCESS_TOKEN"))
    telegram = present("MARKETING_TELEGRAM_CHANNEL_ID") and (
        present("TELEGRAM_BOT_TOKEN") or present("BOT_TOKEN")
        or present("TG_BOT_TOKEN"))
    webhook = present("META_APP_SECRET") and bool(
        [s for s in os.getenv("MARKETING_META_ACCOUNT_IDS", "").split(",") if s.strip()])
    return {
        "no_external_side_effects": not (worker and live),
        "worker": {"enabled":worker,"publishing_master_switch":live},
        "platforms": {
            "instagram": {
                "credentials_present":instagram,
                "transport_enabled":enabled("MARKETING_INSTAGRAM_ENABLED"),
                "image_public_host_configured":present("MARKETING_MEDIA_PUBLIC_HOSTS"),
                "supported_automatic_formats":["image_post"],
                "verified_media_asset_required":True,
                "ready_to_attempt":worker and live and instagram
                    and enabled("MARKETING_INSTAGRAM_ENABLED")
                    and present("MARKETING_MEDIA_PUBLIC_HOSTS"),
                "verification":"CONFIG_ONLY",
            },
            "facebook": {
                "credentials_present":facebook,
                "transport_enabled":enabled("MARKETING_FACEBOOK_ENABLED"),
                "supported_automatic_formats":["text_post"],
                "ready_to_attempt":worker and live and facebook
                    and enabled("MARKETING_FACEBOOK_ENABLED"),
                "verification":"CONFIG_ONLY",
            },
            "telegram": {
                "credentials_present":telegram,
                "transport_enabled":enabled("MARKETING_TELEGRAM_ENABLED"),
                "supported_automatic_formats":["text_post"],
                "registry_check_required":True,
                "ready_to_attempt":worker and live and telegram
                    and enabled("MARKETING_TELEGRAM_ENABLED"),
                "verification":"CONFIG_ONLY",
            },
        },
        "creative_studio": {
            "native_jpeg_cards_implemented": True,
            "pillow_available": pillow_available,
            "public_media_config_valid": studio_public_ready,
            "public_media_enabled": enabled("MARKETING_STUDIO_PUBLIC_ENABLED"),
            "public_base_configured": present("MARKETING_STUDIO_PUBLIC_BASE_URL"),
            "external_reachability_tested": False,
            "generated_images_are_ai_photographs": False,
            "approval_required": True,
        },
        "instagram_events": {
            "signed_webhook_configuration_present":present("META_APP_SECRET"),
            "marketing_bridge_enabled":enabled("MARKETING_META_BRIDGE_ENABLED"),
            "account_allowlist_present":webhook,
            "automated_candidate_preparation_enabled":enabled("MARKETING_FUNNEL_AUTO_PREPARE_ENABLED"),
            "insights_collection_enabled":enabled("MARKETING_INSTAGRAM_INSIGHTS_ENABLED"),
        },
        "notes":[
            "Configuration presence does not verify API scopes, token validity or network delivery.",
            "Instagram image publishing requires an immutable, independently verified studio asset.",
            "Local JPEG cards are real image files; external HTTPS reachability must be verified separately.",
            "Comment candidates do not send direct messages; CRM staging requires operator approval.",
            "Reels, Stories, video, carousel and direct-message webhook triggers are not implemented.",
        ],
    }

def register(router, auth, connect):
    @router.get("/marketing/v1/integrations",dependencies=[Depends(auth)])
    def integrations():
        return status()
