# Marketing Campaign Engine V1 — implementation status

Branch: `crm-local-full-sync-20261124-094358`

## Implemented in repository

- Canonical product catalog references and product digest/stale-content guard.
- AI marketing strategy, editorial plan, generated text drafts, revision history, approval.
- Scheduled publications with timezone/DST validation, explicitly controlled activation.
- Transactional publication claims, fenced heartbeat, uncertain-result reconciliation; publication worker opt-in.
- Instagram image, Facebook text and Telegram text transport code gated by environment flags.
- Verified image-asset registry requires trusted independent registration; actual studio verification is **not** integrated.
- Instagram metric snapshot collector and descriptive optimization/observational comparison.
- Signed Meta archive replay of Instagram comments, bounded comment text, deduplication and delayed-post attribution.
- Product-to-existing-CRM-funnel mappings, Unicode case-insensitive comma-separated alternative keyword/phrase matching.
- Candidate idempotency, opt-in periodic preparation, editor for mappings, and explicit operator staging via the existing CRM `stage-funnel` endpoint.
- Read-only integration readiness UI; credentials are never returned.

## Not yet production-complete

- Image/video creation through the existing AI Studio is NOT CONNECTED end to end. An unverified reference does not authorize publication.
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
`MARKETING_FUNNEL_AUTO_PREPARE_ENABLED`.

The per-product `auto_prepare` switch must also be explicitly enabled. Preparing a funnel candidate never sends messages. The existing CRM staging process validates selected contacts and requires separate operator approval; Meta outbound recipient allowlists still apply. A matching Instagram comment alone is not consent to message the commenter.

## Local verification on the Mac

Do not touch port 5000.

```bash
cd /Volumes/B/Regresolog/content_ai
git fetch product-promotion crm-local-full-sync-20261124-094358
git merge --ff-only FETCH_HEAD
PYTHONPATH=server ./venv/bin/python -m unittest discover -s server -p 'test_marketing_funnel_keywords_v1.py' -v
PYTHONPATH=server ./venv/bin/python -m unittest discover -s server -p 'test_marketing_campaign_core_v1.py' -v
PYTHONPATH=server ./venv/bin/python -m compileall -q server/marketing_campaign_events_v1.py server/marketing_funnel_bridge_v1.py server/marketing_runtime_v1.py server/marketing_integration_status_v1.py
node --check server/static/js/marketing-publication-center-v1.js
git log -1 --oneline
```

These checks are offline; they do not enable external publication, Direct messages, or Telegram sends.
