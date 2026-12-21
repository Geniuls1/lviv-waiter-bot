import os
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import json
import re
from html import unescape

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

QUERIES = [
    '"офіціант" Львів робота',
    '"офіціант" Львів підробіток',
    '"офіціант" Львів банкет',
    '"офіціант" Львів весілля',
    '"офіціант" Львів корпоратив',
    '"офіціант" Львів фуршет',
    '"офіціант" Львів захід OR подія',
    '"офіціант" Львів заміна OR підміна',
    '"офіціант" Львів на зміну',
    '"офіціант" Львів на день',
    '"офіціант" Львів терміново',
    'офіціант Львів вакансія site:work.ua',
    'офіціант Львів вакансія site:robota.ua',
    'офіціант Львів робота site:olx.ua',
    'офіціант Львів робота site:jooble.org',
    'офіціант Львів вакансія site:jobs.ua',
]

def clean(text):
    text = unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())

def search_one(query):
    params = urllib.parse.urlencode({
        "q": query,
        "hl": "uk",
        "gl": "UA",
        "ceid": "UA:uk"
    })

    url = "https://news.google.com/rss/search?" + params

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        root = ET.fromstring(response.read())

    jobs = []

    for item in root.findall(".//item"):
        title = clean(item.findtext("title"))
        link = item.findtext("link")
        description = clean(item.findtext("description"))

        if link and any(word in title.lower() for word in [
            "офіціант", "официант", "офіціантка",
            "waiter", "waitress"
        ]):
            jobs.append({
                "title": title,
                "description": description[:400],
                "link": link
            })

    return jobs

def search_jobs():
    all_jobs = {}

    for query in QUERIES:
        try:
            for job in search_one(query):
                all_jobs[job["link"]] = job
        except Exception as error:
            print(f"Помилка пошуку: {error}")

    return list(all_jobs.values())

def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": text
    }).encode()

    req = urllib.request.Request(url, data=data)

    with urllib.request.urlopen(req, timeout=30) as response:
        result = json.loads(response.read())

    if not result.get("ok"):
        raise RuntimeError("Telegram не прийняв повідомлення")

def main():
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError("Не налаштовано BOT_TOKEN або CHAT_ID")

    jobs = search_jobs()

    if not jobs:
        send_message(
            "🔎 Перевірив роботу офіціанта у Львові. "
            "Нових оголошень не знайшов."
        )
        return

    send_message(f"🍽️ Знайдено оголошень: {len(jobs)}")

    for job in jobs[:15]:
        message = (
            f"🍽️ {job['title']}\n\n"
            f"{job['description']}\n\n"
            f"🔗 {job['link']}"
        )
        send_message(message)

if __name__ == "__main__":
    main()
