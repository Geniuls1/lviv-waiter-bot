
import os
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import json
import re
from html import unescape

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

def clean(text):
    text = unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())

def search_jobs():
    query = '"офіціант" Львів вакансія OR підробіток OR зміна'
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
            "офіціант", "официант", "офіціантка"
        ]):
            jobs.append({
                "title": title,
                "description": description[:400],
                "link": link
            })

    return jobs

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
        send_message("🔎 Перевірив вакансії Львова. Нових оголошень не знайшов.")
        return

    send_message(f"🍽️ Знайдено оголошень: {len(jobs)}")

    for job in jobs[:10]:
        message = (
            f"🍽️ {job['title']}\n\n"
            f"{job['description']}\n\n"
            f"🔗 {job['link']}"
        )
        send_message(message)

if __name__ == "__main__":
    main()
