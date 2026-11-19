# COURSE_INTRO_NAV_V1
# Course-level Telegram pinned introduction and navigation. No Telegram deletion.
import json, os, sqlite3, urllib.request, urllib.error
from datetime import datetime, timezone
from fastapi import HTTPException


def ensure(con):
    con.execute('''CREATE TABLE IF NOT EXISTS course_introductions (
      course_key TEXT PRIMARY KEY, ai_prompt TEXT NOT NULL DEFAULT '',
      intro_text TEXT NOT NULL DEFAULT '', telegram_chat_id TEXT,
      telegram_message_id TEXT, published_at TEXT, updated_at TEXT)''')
    con.commit()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def token():
    return (os.getenv('CLIENT_TELEGRAM_BOT_TOKEN') or os.getenv('TELEGRAM_BOT_TOKEN') or os.getenv('BOT_TOKEN') or '').strip()


def telegram(method, payload):
    tk=token()
    if not tk: raise HTTPException(400,'Відсутній токен Telegram-бота')
    url=os.getenv('TELEGRAM_BOT_API_BASE','https://api.telegram.org').rstrip('/')+'/bot'+tk+'/'+method
    req=urllib.request.Request(url, data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.urlopen(req,timeout=45) as response:
            result=json.load(response)
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode('utf-8','replace')[:900]
        raise HTTPException(502,'Telegram '+method+': '+detail)
    except Exception as exc:
        raise HTTPException(502,'Telegram '+method+': '+str(exc))
    if not result.get('ok'):
        raise HTTPException(502,'Telegram '+method+': '+str(result.get('description','невідома помилка')))
    return result.get('result')


def chat_id_only(value):
    return str(value or '').strip().split(':',1)[0]


# ALL_LESSON_BUTTONS_V1: source of navigation is course_lessons, not publications.
def links(con,course_key,chat_id,intro_message_id=None):
    chat=chat_id_only(chat_id)
    if not chat.startswith('-100') or not chat[4:].isdigit():
        return [], 'Для приватного каналу потрібен числовий chat_id формату -100…'
    lessons=con.execute('SELECT lesson_no,title FROM course_lessons WHERE course_key=? ORDER BY lesson_no',
                        (course_key,)).fetchall()
    items=[]
    intro_url=('https://t.me/c/'+chat[4:]+'/'+str(intro_message_id)) if intro_message_id else None
    for lesson in lessons:
        no=int(lesson['lesson_no'])
        title=str(lesson['title'] or '').strip()
        # Remove duplicate number prefix stored in title.
        import re
        title=re.sub(r'^\s*(?:Урок|Lesson)\s*\d+\s*[.\-/:–—]*\s*','',title,flags=re.I).strip()
        label='Урок '+str(no)+((' / '+title) if title else '')
        if len(label)>62: label=label[:59].rstrip()+'…'
        publication=con.execute('''SELECT telegram_message_id FROM course_publications
            WHERE course_key=? AND lesson_no=? AND part_no=1 AND status='published'
            AND telegram_message_id IS NOT NULL AND telegram_chat_id=?
            ORDER BY id DESC LIMIT 1''',(course_key,no,chat)).fetchone()
        if publication and str(publication['telegram_message_id']).isdigit():
            url='https://t.me/c/'+chat[4:]+'/'+str(publication['telegram_message_id'])
            items.append({'text':label,'url':url})
        elif intro_url:
            # Telegram does not support disabled URL buttons. Until publication,
            # return to the pinned course introduction. Once published, replace URL.
            items.append({'text':'⏳ '+label,'url':intro_url})
        else:
            # On first send, intro message ID is unknown. Use a callback placeholder;
            # it will be replaced immediately after send with a link to the intro.
            items.append({'text':'⏳ '+label,'callback_data':'course_pending_'+str(no)})
    return items,''


def markup(con,course_key,chat_id,intro_message_id=None):
    items,warning=links(con,course_key,chat_id,intro_message_id)
    return {'inline_keyboard':[[item] for item in items]},len(items),warning

def _tg_missing_message(exc):
    # Only recover from an explicit Telegram 400 missing-message response.
    # Do not mask permissions, invalid chat, networking, or other failures.
    message=str(getattr(exc,'detail',exc)).lower()
    return ('error_code":400' in message or 'error_code": 400' in message) and (
        'message to edit not found' in message or 'message_id_invalid' in message)


def _tg_not_modified(exc):
    return 'message is not modified' in str(getattr(exc,'detail',exc)).lower()

def refresh(con,course_key):
    ensure(con)
    row=con.execute('SELECT * FROM course_introductions WHERE course_key=?',(course_key,)).fetchone()
    if not row or not row['telegram_message_id'] or not row['telegram_chat_id']:
        return {'updated':False,'reason':'Вступ ще не опубліковано'}
    keyboard,count,warning=markup(con,course_key,row['telegram_chat_id'],row['telegram_message_id'])
    try:
        telegram('editMessageReplyMarkup',{'chat_id':chat_id_only(row['telegram_chat_id']),
           'message_id':int(row['telegram_message_id']),'reply_markup':keyboard})
    except HTTPException as exc:
        if _tg_missing_message(exc):
            # The introduction was deleted in Telegram. Recreate it and store the NEW id.
            outcome=publish(con,course_key,row['telegram_chat_id'])
            return {'updated':True,'recreated':True,'buttons':outcome['buttons'],
                    'message_id':outcome['message_id'],'warning':outcome.get('warning',''),
                    'pin_warning':outcome.get('pin_warning','')}
        if _tg_not_modified(exc):
            return {'updated':True,'unchanged':True,'buttons':count,'warning':warning}
        raise
    return {'updated':True,'buttons':count,'warning':warning}


def publish(con,course_key,chat_id):
    ensure(con)
    row=con.execute('SELECT * FROM course_introductions WHERE course_key=?',(course_key,)).fetchone()
    if not row or not row['intro_text'].strip(): raise HTTPException(400,'Спочатку збережіть текст вступу')
    chat=chat_id_only(chat_id)
    if not chat: raise HTTPException(400,'Не задано Telegram-канал')
    if len(row['intro_text'])>4096: raise HTTPException(400,'Вступ перевищує 4096 символів Telegram')
    keyboard,count,warning=markup(con,course_key,chat, (row['telegram_message_id'] if chat==chat_id_only(row['telegram_chat_id']) else None))
    payload={'chat_id':chat,'text':row['intro_text'],'reply_markup':keyboard,'disable_web_page_preview':True}
    existing=(str(row['telegram_message_id'] or '').strip() if chat==chat_id_only(row['telegram_chat_id']) else '')
    edited=False
    if existing:
        payload['message_id']=int(existing)
        try:
            telegram('editMessageText',payload)
            mid=int(existing)
            edited=True
        except HTTPException as exc:
            if _tg_not_modified(exc):
                mid=int(existing)
                edited=True
            elif _tg_missing_message(exc):
                # INTRO_MISSING_MESSAGE_FALLBACK_V1: stale/deleted Telegram post.
                # Never retry edit; send a fresh message and persist its real ID.
                existing=''
                payload.pop('message_id',None)
            else:
                raise
    if not existing:
        result=telegram('sendMessage',payload)
        mid=int(result['message_id'])
        con.execute('''UPDATE course_introductions SET telegram_chat_id=?,telegram_message_id=?,published_at=?,updated_at=? WHERE course_key=?''',
                    (chat,str(mid),stamp(),stamp(),course_key))
        con.commit()
        # ALL_LESSON_BUTTONS_V1: replace initial placeholders with intro links.
        updated_markup,_,_=markup(con,course_key,chat,mid)
        try:
            telegram('editMessageReplyMarkup',{'chat_id':chat,'message_id':mid,'reply_markup':updated_markup})
        except HTTPException as exc:
            if 'message is not modified' not in str(exc.detail).lower():
                raise
    pin_warning=''
    try: telegram('pinChatMessage',{'chat_id':chat,'message_id':mid,'disable_notification':True})
    except Exception as exc: pin_warning=str(exc)
    return {'message_id':mid,'buttons':count,'warning':warning,'pin_warning':pin_warning,'edited':edited}
