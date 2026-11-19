"""Ordered Telegram lesson publication flow."""

import json
import urllib.request
from typing import Callable


def send_text(bot_api_base, token, chat_id, text):
    """Send one ordinary Telegram text message."""
    text = str(text or "").strip()

    if not text:
        return None

    if len(text) > 4096:
        raise ValueError(
            "Текст повідомлення перевищує 4096 символів"
        )

    payload = {
        "chat_id": chat_id,
        "text": text,
    }

    url = (
        bot_api_base.rstrip("/")
        + "/bot" + token + "/sendMessage"
    )

    request = urllib.request.Request(
        url,
        data=json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram не підтвердив відправлення повідомлення"
        )

    return result


def send_buttons(bot_api_base, token, chat_id, text, buttons):
    """Send one Telegram message with URL buttons."""
    rows = []

    for button in buttons:
        title = str(button.get("text") or "").strip()
        url = str(button.get("url") or "").strip()

        if not title or not url:
            raise ValueError("Кнопка без назви або URL")

        rows.append([{
            "text": title[:64],
            "url": url,
        }])

    if not rows:
        raise ValueError("Немає кнопок для публікації")

    payload = {
        "chat_id": chat_id,
        "text": text,
        "reply_markup": {
            "inline_keyboard": rows,
        },
    }

    url = (
        bot_api_base.rstrip("/")
        + "/bot" + token + "/sendMessage"
    )

    request = urllib.request.Request(
        url,
        data=json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram не підтвердив публікацію кнопок"
        )

    return result


def build_lesson_plan(
    intro,
    lecture_url,
    practice,
    additional_posts,
    conclusion,
    methodology_links,
):
    """Build ordered lesson steps without sending anything."""

    if not lecture_url:
        raise ValueError("Відсутнє посилання на лекцію")

    if not methodology_links:
        raise ValueError("Відсутні посилання на методички")

    plan = []

    if str(intro or "").strip():
        plan.append({
            "type": "text",
            "name": "Вступ",
            "text": intro,
        })

    plan.append({
        "type": "video",
        "name": "Відеоурок",
    })

    plan.append({
        "type": "buttons",
        "name": "Лекція",
        "text": "📖 Лекція уроку",
        "buttons": [{
            "text": "📖 Читати лекцію",
            "url": lecture_url,
        }],
    })

    if str(practice or "").strip():
        plan.append({
            "type": "text",
            "name": "Практика",
            "text": practice,
        })

    for index, post in enumerate(additional_posts or [], 1):
        if str(post or "").strip():
            plan.append({
                "type": "text",
                "name": f"Додатковий пост {index}",
                "text": post,
            })

    if str(conclusion or "").strip():
        plan.append({
            "type": "text",
            "name": "Висновок",
            "text": conclusion,
        })

    plan.append({
        "type": "buttons",
        "name": "Методички",
        "text": "📚 Методичні матеріали уроку",
        "buttons": [
            {"text": title, "url": url}
            for title, url in methodology_links
        ],
    })

    return plan


def publish_plan(
    plan,
    bot_api_base,
    token,
    chat_id,
    send_video: Callable,
):
    """Publish the approved lesson sequence."""

    results = []

    for step in plan:
        kind = step["type"]

        if kind == "text":
            result = send_text(
                bot_api_base,
                token,
                chat_id,
                step["text"],
            )

        elif kind == "video":
            result = send_video()

        elif kind == "buttons":
            result = send_buttons(
                bot_api_base,
                token,
                chat_id,
                step["text"],
                step["buttons"],
            )

        else:
            raise ValueError(
                f"Невідомий тип публікації: {kind}"
            )

        if not result or not result.get("ok"):
            raise RuntimeError(
                f"Помилка публікації: {step['name']}"
            )

        results.append({
            "name": step["name"],
            "result": result,
        })

    return results
