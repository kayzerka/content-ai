#!/usr/bin/env python3
"""Guarded local patch for Telegram Business -> CRM birthday capture.

Usage: python3 crm_telegram_birthday_patch.py [--apply]
Dry-run by default. No network access or server restarts.
"""
import argparse
import ast
import difflib
import hashlib
from pathlib import Path
from datetime import datetime, timezone

TARGET = Path('crm_telegram_intake_v1.py')
OLD = '''        cid = ingest_lead(db, **{key: normalized[key] for key in
            ("platform", "external_id", "event_id", "display_name", "event_type")})
        return {"handled": True, "contact_id": cid, "platform": "telegram_business"}'''
NEW = '''        cid = ingest_lead(db, **{key: normalized[key] for key in
            ("platform", "external_id", "event_id", "display_name", "event_type")})

        # Business identities stay namespaced by their connection ID.
        # Capture only incoming customer text, never send a message.
        # Birthday extraction requires an existing, explicit pending request.
        body = message.get("text")
        if not isinstance(body, str):
            body = message.get("caption")
        birthday_status = "no_text"
        if isinstance(body, str) and body.strip():
            from crm_birthday_capture_v1 import process_message
            with db:
                birthday_status = process_message(
                    db,
                    platform=normalized["platform"],
                    chat_id=str(message["chat"]["id"]),
                    message_id=normalized["message_id"],
                    contact_id=cid,
                    direction="incoming",
                    text=body,
                )
        return {
            "handled": True,
            "contact_id": cid,
            "platform": "telegram_business",
            "birthday_status": birthday_status,
        }'''

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--apply', action='store_true')
    args = p.parse_args()
    if not TARGET.is_file():
        raise SystemExit('ERROR: Run from CRM server directory; target missing')
    original = TARGET.read_text(encoding='utf-8')
    if original.count(OLD) != 1:
        raise SystemExit('STOP: expected code not found exactly once; no changes made')
    patched = original.replace(OLD, NEW, 1)
    ast.parse(patched)
    print('SYNTAX: PASS')
    print('SOURCE SHA256:', hashlib.sha256(original.encode()).hexdigest())
    print('=== PATCH DIFF ===')
    print(''.join(difflib.unified_diff(original.splitlines(True), patched.splitlines(True), fromfile=str(TARGET), tofile=str(TARGET)+' (patched)')))
    if not args.apply:
        print('DRY RUN: no project files modified')
        return
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = TARGET.with_name(TARGET.name + '.backup_' + stamp)
    backup.write_bytes(TARGET.read_bytes())
    try:
        TARGET.write_text(patched, encoding='utf-8')
        ast.parse(TARGET.read_text(encoding='utf-8'))
    except Exception:
        TARGET.write_bytes(backup.read_bytes())
        raise
    print('PATCH APPLIED:', TARGET)
    print('BACKUP:', backup)
    print('No environment variables changed. No messages sent. No server restarted.')

if __name__ == '__main__':
    main()
