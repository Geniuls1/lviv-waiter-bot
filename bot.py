
import os
import requests
import hashlib
import json

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

KEYWORDS = [
    "офіціант",
    "офіціантка",
    "банкет",
    "весілля",
    "корпоратив",
    "підміна",
    "на захід",
    "разова робота"
]

SOURCES = [
    "https://www.work.ua/jobs-lviv/",
    "https://www.olx.ua/uk/rabota/lvov/"
]


def send_message(text):
    if not TOKEN or not CHAT_ID:
        print("Не налаштовано Telegram!")
        return

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": text,
            "disable_web_page_preview": True
        },
        timeout=20
    )


def search_jobs():
    found = []

    for source in SOURCES:
        try:
            response = requests.get(
                source,
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=20
            )
            response.raise_for_status()

            for keyword in KEYWORDS:
                if keyword.lower() in response.text.lower():
                    found.append(
                        f"Знайдено можливу вакансію за словом "
                        f"«{keyword}»:\n{source}"
                    )
                    break

        except requests.RequestException as error:
            print(f"Помилка {source}: {error}")

    return found


def main():
    seen_file = "seen.json"

    try:
        with open(seen_file, "r", encoding="utf-8") as file:
            seen = set(json.load(file))
    except (FileNotFoundError, json.JSONDecodeError):
        seen = set()

    for job in search_jobs():
        job_id = hashlib.sha256(job.encode()).hexdigest()

        if job_id not in seen:
            send_message(
                "🔔 Можлива вакансія у Львові!\n\n" + job
            )
            seen.add(job_id)

    with open(seen_file, "w", encoding="utf-8") as file:
        json.dump(list(seen), file)


if __name__ == "__main__":
    main()

