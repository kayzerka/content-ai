#!/usr/bin/env python3
"""Local Telegram Business -> CRM worker. No outbound Telegram messages.

Run from the CRM server directory. Initially defaults to --once --dry-run.
Only one consumer may use getUpdates for the client bot.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = ROOT / 'crm_telegram_business_worker.sqlite3'

def load_env():
    for file in (ROOT.parent / '.env', ROOT / '.env'):
        if file.exists():
            for raw in file.read_text(errors='replace').splitlines():
                s = raw.strip()
                if not s or s.startswith('#') or '=' not in s:
                    continue
                k,v = s.split('=',1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

def api(token, method, params):
    url = 'https://api.telegram.org/bot' + token + '/' + method
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method='POST')
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = json.load(resp)
    if not payload.get('ok'):
        raise RuntimeError('Telegram API returned not-ok')
    return payload['result']

def db_open():
    db = sqlite3.connect(str(STATE))
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA busy_timeout=5000')
    db.execute('CREATE TABLE IF NOT EXISTS events (update_id INTEGER PRIMARY KEY, event_type TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT \'pending\', error TEXT, received_at TEXT DEFAULT CURRENT_TIMESTAMP)')
    db.commit()
    return db

def store(db, update):
    kind = ','.join(k for k in update if k != 'update_id')
    db.execute('INSERT OR IGNORE INTO events(update_id,event_type,payload) VALUES(?,?,?)', (update['update_id'], kind, json.dumps(update, ensure_ascii=False)))
    db.commit()

def process(db, update):
    uid = update['update_id']
    row = db.execute('SELECT status FROM events WHERE update_id=?', (uid,)).fetchone()
    if row and row[0] == 'done':
        return
    if isinstance(update.get('business_message'), dict):
        from crm_telegram_intake_v1 import intake_business_update
        result = intake_business_update(update)
        if not isinstance(result, dict):
            raise RuntimeError('CRM intake returned non-dict')
        if not result.get('handled'):
            reason = str(result.get('reason', 'unknown'))
            message = update.get('business_message') or {}
            sender = message.get('from') or {}
            owner = os.getenv('CRM_TELEGRAM_BUSINESS_OWNER_USER_ID', '').strip()
            connection = str(message.get('business_connection_id') or '')
            allowed = {
                x.strip() for x in os.getenv(
                    'CRM_TELEGRAM_BUSINESS_CONNECTION_IDS', ''
                ).split(',') if x.strip()
            }
            if (
                reason == 'business_message_ineligible'
                and owner
                and connection in allowed
                and str(sender.get('id')) == owner
            ):
                print('OWN_OUTGOING_MESSAGE', uid, 'SKIPPED', flush=True)
            elif reason == 'excluded' and connection in allowed:
                print('EXCLUDED_CUSTOMER_MESSAGE', uid, 'SKIPPED', flush=True)
            else:
                raise RuntimeError(
                    'CRM did not handle business message: ' + reason
                )
        else:
            print('BUSINESS_MESSAGE', uid, 'HANDLED', flush=True)
    else:
        print('NON_BUSINESS_UPDATE', uid, 'ARCHIVED', flush=True)
    db.execute('UPDATE events SET status=\'done\', error=NULL WHERE update_id=?', (uid,))
    db.commit()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='Process updates in CRM and acknowledge them')
    ap.add_argument('--loop', action='store_true', help='Keep polling (requires --apply)')
    args = ap.parse_args()
    if args.loop and not args.apply:
        ap.error('--loop requires --apply')
    load_env()
    token = os.getenv('CLIENT_TELEGRAM_BOT_TOKEN')
    if not token:
        sys.exit('CLIENT_TELEGRAM_BOT_TOKEN missing')
    if args.apply and os.getenv('CRM_TELEGRAM_BUSINESS_ENABLED') != '1':
        sys.exit('CRM_TELEGRAM_BUSINESS_ENABLED must be 1 to apply')
    if args.apply and (not os.getenv('CRM_TELEGRAM_BUSINESS_CONNECTION_IDS') or not os.getenv('CRM_TELEGRAM_BUSINESS_OWNER_USER_ID')):
        sys.exit('Business connection allowlist or owner ID missing')
    db = db_open()
    print('MODE:', 'APPLY' if args.apply else 'DRY_RUN', 'OUTBOUND: DISABLED', flush=True)
    last_birthday_sync = 0.0

    while True:
        try:
            # Retry CRM -> Birthday Registry sync every 5 minutes.
            # This does not send Telegram messages.
            now_monotonic = time.monotonic()
            if now_monotonic - last_birthday_sync >= 300:
                last_birthday_sync = now_monotonic
                try:
                    from crm_birthday_registry_sync_v1 import sync_registry
                    result = sync_registry()
                    print(
                        'BIRTHDAY_REGISTRY_SYNC',
                        result.get('ok'),
                        flush=True,
                    )
                except Exception as exc:
                    print(
                        'BIRTHDAY_REGISTRY_SYNC_ERROR',
                        type(exc).__name__,
                        str(exc)[:180],
                        file=sys.stderr,
                        flush=True,
                    )

            # Process archived events first. This permits safe recovery after interruption.
            if args.apply:
                rows = db.execute("SELECT payload FROM events WHERE status='pending' ORDER BY update_id").fetchall()
                for (raw,) in rows:
                    process(db, json.loads(raw))
            # Advance offset only past durably archived AND processed events.
            rows = db.execute(
                'SELECT update_id, status FROM events ORDER BY update_id'
            ).fetchall()
            acknowledged = None
            for event_id, status in rows:
                if status != 'done':
                    break
                acknowledged = event_id
            offset = (
                acknowledged + 1
                if acknowledged is not None and args.apply
                else None
            )
            params = {'timeout': 15 if args.loop else 0, 'limit': 100}
            if offset is not None:
                params['offset'] = offset
            updates = api(token, 'getUpdates', params)
            print('UPDATES:', len(updates), flush=True)
            for update in updates:
                store(db, update)
                if args.apply:
                    process(db, update)
                else:
                    print('ARCHIVED:', update['update_id'], ','.join(k for k in update if k != 'update_id'), flush=True)
            if not args.loop:
                break
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print('WORKER_ERROR:', type(exc).__name__, str(exc)[:180], file=sys.stderr, flush=True)
            if not args.loop:
                sys.exit(1)
            time.sleep(5)
    print('STATE:', STATE.name, 'PORTS: UNTOUCHED', flush=True)

if __name__ == '__main__':
    main()
