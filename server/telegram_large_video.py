
import os
from pathlib import Path

MAX_LOCAL_UPLOAD_BYTES = 2_000_000_000


def inspect_video(path):
    video = Path(path).resolve()

    if not video.is_file():
        raise FileNotFoundError(f"Відео не знайдено: {video}")

    size = video.stat().st_size

    if size == 0:
        raise ValueError("Відеофайл порожній")

    if size > MAX_LOCAL_UPLOAD_BYTES:
        raise ValueError("Файл перевищує ліміт локального Bot API")

    return {
        "path": str(video),
        "size_bytes": size,
        "size_mb": round(size / 1_000_000, 2),
        "ready": True,
    }


def send_large_video(token, chat_id, video_path, caption=""):
    import requests
    from requests_toolbelt.multipart.encoder import MultipartEncoder

    info = inspect_video(video_path)

    if not token or not chat_id:
        raise ValueError("Потрібні токен бота та chat_id")

    if len(caption) > 1024:
        raise ValueError("Підпис відео перевищує 1024 символи")

    url = f"{os.getenv("TELEGRAM_BOT_API_BASE", "http://127.0.0.1:8081").rstrip("/")}/bot{token}/sendVideo"

    with open(info["path"], "rb") as video:
        encoder = MultipartEncoder(
            fields={
                "chat_id": str(chat_id),
                "caption": caption,
                "supports_streaming": "true",
                "video": (
                    Path(info["path"]).name,
                    video,
                    "video/mp4",
                ),
            }
        )

        response = requests.post(
            url,
            data=encoder,
            headers={"Content-Type": encoder.content_type},
            timeout=(15, 1800),
        )

    response.raise_for_status()
    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram відхилив відео: {result.get('description', 'невідома помилка')}"
        )

    return result
