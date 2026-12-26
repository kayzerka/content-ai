from pathlib import Path
"""Local Telegram polling bridge for the existing course webhook."""

import os
import json
import time

import requests


def _run():
    from crm_warm_group_intake_v1 import process_group_update
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).with_name(".env"))
    token = os.getenv("CLIENT_TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("CLIENT_TELEGRAM_BOT_TOKEN не налаштовано")

    base = os.getenv(
        "TELEGRAM_LOCAL_API_URL",
        "http://127.0.0.1:8081",
    ).rstrip("/")

    api = f"{base}/bot{token}"
    offset_file = Path(__file__).with_name(".telegram_local_offset")
    offset = (
        int(offset_file.read_text(encoding="utf-8").strip())
        if offset_file.exists()
        else None
    )

    print("[telegram-local] polling bridge ready", flush=True)

    while True:
        try:
            params = {"timeout": 25}
            if os.getenv("CRM_WARM_GROUP_CHAT_ID", "").strip() or os.getenv("CRM_COURSE_INVITES_ENABLED") == "1":
                params["allowed_updates"] = json.dumps(["message","edited_message","callback_query","my_chat_member","chat_member","chat_join_request"])
            if offset is not None:
                params["offset"] = offset

            response = requests.get(
                f"{api}/getUpdates",
                params=params,
                timeout=35,
            )
            response.raise_for_status()
            result = response.json()

            if not result.get("ok"):
                raise RuntimeError("Telegram getUpdates returned an error")

            for update in result.get("result", []):
                update_id = update["update_id"]

                if "chat_join_request" in update and os.getenv("CRM_COURSE_INVITES_ENABLED") == "1":
                    from crm_course_telegram_v1 import handle_join
                    from routes.crm_api_v1 import db_connect
                    db = db_connect()
                    try:
                        handled = handle_join(db, update["chat_join_request"])
                    finally:
                        db.close()
                    if handled:
                        offset = update_id + 1
                        offset_file.write_text(str(offset), encoding="utf-8")
                        continue

                from crm_telegram_campaign_invites_v1 import invitation_command, handle_verified_start
                candidate = update.get("message")
                if isinstance(candidate, dict) and invitation_command(candidate.get("text")):
                    from routes.crm_api_v1 import db_connect
                    invite_result = handle_verified_start(db_connect, update, verified_by_adapter=True)
                    if invite_result is not None:
                        offset = update_id + 1
                        offset_file.write_text(str(offset), encoding="utf-8")
                        continue

                if os.getenv("CRM_GRAPH_INBOUND_ENABLED") == "1":
                    from routes.crm_api_v1 import db_connect
                    from crm_campaign_graph_inbound_v1 import accept_verified_inbound
                    from crm_telegram_intake_v1 import excluded_ids
                    message = update.get("message") or {}
                    chat = message.get("chat") or {}
                    sender = message.get("from") or {}
                    text = message.get("text")
                    if (chat.get("type") == "private" and not sender.get("is_bot")
                        and chat.get("id") and chat.get("id") == sender.get("id")
                        and str(chat["id"]) not in excluded_ids()
                        and isinstance(text,str) and text.strip()
                        and type(message.get("date")) is int
                        and 0 <= time.time()-message["date"] < 86400):
                        graph_result = accept_verified_inbound(db_connect,channel="telegram",
                            provider_sender_id=str(chat["id"]),provider_event_id="telegram:"+str(update_id),
                            verified_by_adapter=True,message_text=text)
                        if graph_result.get("graph_owned"):
                            from crm_telegram_intake_v1 import intake_update
                            intake_result = intake_update(update)
                            if not intake_result.get("handled"):
                                raise RuntimeError("graph_owned_crm_intake_failed")
                            offset = update_id + 1
                            offset_file.write_text(str(offset), encoding="utf-8")
                            continue

                if os.getenv("CRM_LAUNCH_INBOUND_ENABLED") == "1":
                    from crm_launch_inbound_v1 import telegram_update
                    from routes.crm_api_v1 import db_connect
                    telegram_update(db_connect, update, verified=True)

                intake = process_group_update(update)
                if intake.get("handled") and "chat_member" in update:
                    offset = update_id + 1
                    offset_file.write_text(str(offset), encoding="utf-8")
                    print("[telegram-local] CRM warm group:", intake, flush=True)
                    continue

                forwarded = requests.post(
                    "http://127.0.0.1:8000/api/telegram/funnel/webhook",
                    json=update,
                    headers={
                        "X-CRM-Webhook-Secret":
                            os.getenv(
                                "CRM_TELEGRAM_WEBHOOK_SECRET", ""
                            ).strip()
                    },
                    timeout=120,
                )
                forwarded.raise_for_status()

                payload = forwarded.json()
                if payload.get("ok") is False:
                    print(
                        "[telegram-local] rejected:",
                        "update_id=", update_id,
                        "type=", ",".join(
                            k for k in update
                            if k != "update_id"
                        ),
                        "reason=", str(payload.get("error") or "unknown")[:120],
                        flush=True,
                    )
                    if payload.get("error") == "chat_id missing":
                        offset = update_id + 1
                        offset_file.write_text(str(offset), encoding="utf-8")
                        continue
                    raise RuntimeError(
                        "Локальний обробник відхилив Telegram update"
                    )

                offset = update_id + 1
                offset_file.write_text(str(offset), encoding="utf-8")

        except KeyboardInterrupt:
            print("[telegram-local] stopped", flush=True)
            return
        except Exception as exc:
            print(
                "[telegram-local] error:",
                type(exc).__name__,
                "request failed; inspect configuration",
                flush=True,
            )
            time.sleep(5)


def run():
    # One consumer per checkout, including manually launched bridges.
    import fcntl
    lock_path = Path(__file__).with_name(".telegram_local_offset.lock")
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("[telegram-local] another bridge owns the polling lock", flush=True)
            return
        _run()


if __name__ == "__main__":
    run()
