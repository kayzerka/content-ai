"""Explicit channel-only text publishing. Never broadcasts to CRM contacts."""
import os
from html import escape
from telegram_module import db, token, send_to_chat

def configured_target():
    if os.getenv("MARKETING_TELEGRAM_ENABLED","0")!="1":
        return None
    target=os.getenv("MARKETING_TELEGRAM_CHANNEL_ID","").strip()
    if not target or not token():
        return None
    conn=db()
    try:
        row=conn.execute("SELECT chat_id FROM telegram_chats WHERE chat_id=? AND enabled=1 AND type='channel'",(target,)).fetchone()
        return str(row[0]) if row else None
    finally:
        conn.close()

def publish(job,item):
    if os.getenv("MARKETING_PUBLICATION_LIVE_ENABLED","0")!="1":
        raise ValueError("live_disabled")
    target=configured_target()
    if not target or job["platform"]!="telegram":
        raise ValueError("telegram_channel_not_configured")
    if item["brief"]["format"].strip().lower() not in ("text","post","текст","пост","текстовий пост"):
        raise ValueError("unsupported_telegram_format")
    text=item.get("text")
    if not isinstance(text,str) or not text.strip() or len(text)>4096:
        raise ValueError("invalid_telegram_text")
    response=send_to_chat(target,escape(text))
    result=response.get("result") or {}
    if response.get("ok") is not True or str((result.get("chat") or {}).get("id"))!=target or type(result.get("message_id")) is not int:
        raise ValueError("telegram_confirmation_missing")
    return target+":"+str(result["message_id"])

def transports():
    return {"telegram":publish} if configured_target() else {}
