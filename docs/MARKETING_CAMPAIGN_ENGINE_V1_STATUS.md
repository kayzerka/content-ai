# Marketing Campaign Engine V1 — implementation status

Branch: `crm-local-full-sync-20261124-094358`

## Implemented in repository

- Canonical product catalog references and product digest/stale-content guard.
- AI marketing strategy, editorial plan, generated text drafts, revision history, approval.
- Scheduled publications with timezone/DST validation, explicitly controlled activation.
- Transactional publication claims, fenced heartbeat, uncertain-result reconciliation; publication worker opt-in.
- Instagram image, Facebook text and Telegram text transport code gated by environment flags.
- Native AI Studio supports locally generated original 1080×1350 JPEG editorial cards (burgundy, navy and ivory), authenticated preview, image revisions, explicit visual selection and SHA-256 integrity validation. Templates are not generative AI photos. The Instagram media transport resolves the selected, locally verified image only when an explicit, allowlisted HTTPS public endpoint is configured.
- Read-only publication preflight checks approved content revisions, supported formats, platform restrictions, image selection and local media file integrity; campaign activation is blocked on preflight failures.
- AI-generated plan formats outside supported transports are marked for manual review. The transactional publication worker also rechecks campaign preflight before claiming external work.
- Offline seven-day `horary_five` contract test (with stubbed AI and transport) covers canonical product→strategy→plan→7 draft texts→7 JPEG cards→approval→schedule→activation→no-send worker→analytics. This test is a code fixture, not a real campaign and not a production delivery.
- Instagram metric snapshot collector and descriptive optimization/observational comparison.
- Signed Meta archive replay of Instagram comments, bounded comment text, deduplication and delayed-post attribution.
- Product-to-existing-CRM-funnel mappings, Unicode case-insensitive comma-separated alternative keyword/phrase matching.
- Candidate idempotency, opt-in periodic preparation, editor for mappings, and explicit operator staging via the existing CRM `stage-funnel` endpoint.
- Read-only integration readiness UI; credentials are never returned.

## Not yet production-complete

- AI photographic image generation, real video generation, and integration with any external media model remain unimplemented. Native branded JPEG card generation is implemented; a real-world Instagram delivery has **not** been verified.
- The public-media endpoint is preview-only by default. A reachable HTTPS address is not validated automatically. A locally verified image can still fail external provider fetching, and automatic publishing remains disabled.
- Instagram Reels, Stories, carousel, TikTok and YouTube publication transports are NOT IMPLEMENTED.
- Instagram Direct inbound campaign attribution and message triggers are NOT IMPLEMENTED.
- Conversion/booking/payment attribution, adaptive optimization, real provider API live testing and complete end-to-end campaign tests remain incomplete.
- `Marketing campaign Instagram integration regression` GitHub Actions runs report failure before any job steps; there is no evidence of a passing CI run. Inspect repository Actions/runner availability.

## Safety defaults

All are disabled unless explicitly configured:
`MARKETING_WORKER_ENABLED`,
`MARKETING_PUBLICATION_LIVE_ENABLED`,
`MARKETING_INSTAGRAM_ENABLED`,
`MARKETING_FACEBOOK_ENABLED`,
`MARKETING_TELEGRAM_ENABLED`,
`MARKETING_META_BRIDGE_ENABLED`,
`MARKETING_INSTAGRAM_INSIGHTS_ENABLED`,
`MARKETING_FUNNEL_AUTO_PREPARE_ENABLED`,
`MARKETING_STUDIO_PUBLIC_ENABLED`.

The per-product `auto_prepare` switch must also be explicitly enabled. Preparing a funnel candidate never sends messages. The existing CRM staging process validates selected contacts and requires separate operator approval; Meta outbound recipient allowlists still apply. A matching Instagram comment alone is not consent to message the commenter.

## Native JPEG Studio

Images are written to `server/data/marketing_studio_cards/` (ignored by Git) and associated with their original content revision. The authenticated `GET .../studio-assets/{asset_id}` endpoint is available for preview even when public delivery is disabled.

To *consider* generated JPEG files for automatic Instagram image posting, the site must have a real HTTPS endpoint reachable by Meta, the application must be configured to serve `/marketing-media/v1/{asset_id}.jpg` from that host, and these variables must be set by the operator on the appropriate deployment:

```env
MARKETING_STUDIO_PUBLIC_ENABLED=1
MARKETING_STUDIO_PUBLIC_BASE_URL=https://your-real-publishing-domain.example
MARKETING_MEDIA_PUBLIC_HOSTS=your-real-publishing-domain.example
```

The example domain above is a placeholder, not a usable URL. Do not enable these values unless the domain and public accessibility have been independently verified. The public URL is only created when the host appears on the allowlist. This does **not** enable live posting: `MARKETING_PUBLICATION_LIVE_ENABLED`, `MARKETING_WORKER_ENABLED`, platform credentials, and the Instagram transport switch remain separate. Once a campaign is ACTIVE, its visual selection cannot be changed by the studio API. Local verified media files must remain accessible to the public-serving process.

For the basic preview-only experience, leave the public toggle off. The studio requires Pillow and an available Unicode TrueType font (for example Arial Unicode on macOS or DejaVu Sans on Linux). It does not require a media AI API key.

## Local verification on the Mac

Do not touch port 5000.

```bash
cd /Volumes/B/Regresolog/content_ai
git fetch product-promotion crm-local-full-sync-20261124-094358
git merge --ff-only FETCH_HEAD
PYTHONPATH=server ./venv/bin/python -m unittest discover -s server -p 'test_marketing_funnel_keywords_v1.py' -v
PYTHONPATH=server ./venv/bin/python -m unittest discover -s server -p 'test_marketing_campaign_core_v1.py' -v
PYTHONPATH=server ./venv/bin/python -m unittest discover -s server -p 'test_marketing_studio_cards_v1.py' -v
PYTHONPATH=server ./venv/bin/python -m unittest discover -s server -p 'test_marketing_horary_full_route_v1.py' -v
PYTHONPATH=server ./venv/bin/python -m compileall -q server/marketing_campaign_events_v1.py server/marketing_funnel_bridge_v1.py server/marketing_runtime_v1.py server/marketing_integration_status_v1.py server/marketing_studio_cards_v1.py server/marketing_campaign_preflight_v1.py server/marketing_verified_assets_v1.py
node --check server/static/js/marketing-publication-center-v1.js
git log -1 --oneline
```

These checks are offline; they do not enable external publication, Direct messages, or Telegram sends.
