import argparse
import json
import sqlite3
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import dotenv_values

from crm_instagram_ingest import ingest_instagram_event


BASE = "https://graph.facebook.com/v25.0"
ROOT = Path(__file__).resolve().parent
ENV = dotenv_values(ROOT / ".env")
TOKEN = (ENV.get("FB_PAGE_ACCESS_TOKEN") or "").strip()
PAGE_ID = (ENV.get("FB_PAGE_ID") or "").strip()
IG_ID = (ENV.get("IG_USER_ID") or "").strip()
CRM = ROOT / "data/crm_v1.sqlite"
STATE = ROOT / "data/instagram_dm_import_progress.json"

MAX_PAGES = 1000


def pages(session, path, params):
    url = f"{BASE}/{path}"
    seen_urls = set()

    for page_number in range(1, MAX_PAGES + 1):
        if url in seen_urls:
            raise RuntimeError("PAGINATION_LOOP")
        seen_urls.add(url)

        for attempt in range(3):
            try:
                response = session.get(
                    url,
                    params={**params, "access_token": TOKEN}
                    if page_number == 1 else None,
                    timeout=30,
                )
                payload = response.json()

                if response.ok and "error" not in payload:
                    break

                error = payload.get("error", {})
                code = error.get("code")
                subcode = error.get("error_subcode")

                if code in (4, 17, 32, 613) and attempt < 2:
                    time.sleep(2 ** (attempt + 1))
                    continue

                raise RuntimeError(
                    f"META_ERROR code={code} subcode={subcode}"
                )
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))

        yield payload.get("data", []) or []

        next_url = payload.get("paging", {}).get("next")
        if next_url:
            parsed = urlparse(next_url)
            if parsed.scheme != "https" or parsed.hostname != "graph.facebook.com":
                raise RuntimeError("UNTRUSTED_PAGINATION_URL")

        url = next_url
        if not url:
            return

    raise RuntimeError("MAX_PAGES_EXCEEDED")


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"completed_conversations": [], "failed_conversations": {}}


def save_state(state):
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    temporary.replace(STATE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    if not TOKEN or not PAGE_ID or not IG_ID:
        raise SystemExit("ERROR: META_CONFIGURATION_MISSING")

    if not CRM.exists():
        raise SystemExit("ERROR: CRM_NOT_FOUND")

    state = load_state() if args.apply else {
        "completed_conversations": [],
        "failed_conversations": {},
    }

    completed = set(state["completed_conversations"])
    stats = Counter()
    seen_messages = set()
    seen_conversations = set()

    session = requests.Session()

    print(
        "MODE:", "APPLY" if args.apply else "DRY_RUN",
        flush=True,
    )

    try:
        for batch in pages(
            session,
            f"{PAGE_ID}/conversations",
            {
                "platform": "instagram",
                "fields": "id,updated_time",
                "limit": 25,
            },
        ):
            for conversation in batch:
                conv_id = str(conversation.get("id") or "")
                if not conv_id or conv_id in seen_conversations:
                    continue

                seen_conversations.add(conv_id)
                stats["conversations_seen"] += 1

                if conv_id in completed:
                    stats["previously_completed"] += 1
                    continue

                pending = []
                conversation_message_ids = set()

                try:
                    for messages in pages(
                        session,
                        f"{conv_id}/messages",
                        {
                            "fields": "id,message,from,created_time",
                            "limit": 25,
                        },
                    ):
                        for msg in messages:
                            msg_id = str(msg.get("id") or "")
                            sender = str(
                                (msg.get("from") or {}).get("id") or ""
                            )
                            body = str(msg.get("message") or "").strip()

                            if not msg_id or msg_id in conversation_message_ids:
                                continue

                            conversation_message_ids.add(msg_id)
                            stats["messages_seen"] += 1

                            if sender == IG_ID:
                                stats["own_messages"] += 1
                                continue

                            if not sender:
                                stats["missing_sender"] += 1
                                continue

                            if not body:
                                stats["empty_messages"] += 1
                                continue

                            pending.append((sender, msg_id, body))

                    for sender, msg_id, body in pending:
                        if msg_id in seen_messages:
                            continue
                        seen_messages.add(msg_id)
                        stats["incoming_text"] += 1

                        if args.apply:
                            result = ingest_instagram_event(
                                external_user_id=sender,
                                external_event_id=msg_id,
                                event_type="instagram_message",
                                text=body,
                                crm_path=CRM,
                            )
                            stats[result["status"]] += 1

                    stats["conversations_completed"] += 1

                    if args.apply:
                        completed.add(conv_id)
                        state["completed_conversations"] = sorted(completed)
                        state["failed_conversations"].pop(conv_id, None)
                        save_state(state)

                except Exception as exc:
                    stats["conversations_failed"] += 1
                    reason = str(exc)[:160]

                    if args.apply:
                        state["failed_conversations"][conv_id] = reason
                        save_state(state)

                    print(
                        "SKIPPED_CONVERSATION:",
                        stats["conversations_seen"],
                        "REASON:", reason,
                        flush=True,
                    )

                if stats["conversations_seen"] % 10 == 0:
                    print(
                        "PROGRESS:",
                        "conversations=", stats["conversations_seen"],
                        "messages=", stats["messages_seen"],
                        "incoming=", stats["incoming_text"],
                        "failed=", stats["conversations_failed"],
                        flush=True,
                    )

    except KeyboardInterrupt:
        print("\nINTERRUPTED: progress retained for completed APPLY conversations")
    except Exception as exc:
        print("SCAN_ERROR:", type(exc).__name__, str(exc)[:160])

    print("\n=== SUMMARY ===")
    for key in sorted(stats):
        print(f"{key.upper()}:", stats[key])

    print("CRM_WRITES:", "ENABLED" if args.apply else "0")
    print("PROGRESS_FILE:", STATE if args.apply else "NOT_WRITTEN")


if __name__ == "__main__":
    main()
