
import os
import re
import json
import urllib.request
from html.parser import HTMLParser

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

CHANNELS = [
    "waiters_lviv",
    "lvivjob",
    "jobslviv",
    "yerobotalv",
]

KEYWORDS = [
    "офіціант",
    "официант",
    "офіціантка",
    "офіціанти",
    "помічник офіціанта",
    "ранер",
    "waiter",
    "waitress",
]

EVENT_WORDS = [
    "банкет",
    "весілля",
    "корпоратив",
    "фуршет",
    "захід",
    "подія",
    "підміна",
    "заміна",
]

class MessageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if self.depth:
            if tag not in ["br", "img", "hr", "input"]:
                self.depth += 1
        elif tag == "div" and "tgme_widget_message_text" in attrs.get("class", ""):
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)

def get_page(channel):
    url = f"https://t.me/s/{channel}"

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")

def get_posts(channel):
    html = get_page(channel)
    chunks = re.split(
        r'<div class="tgme_widget_message_wrap',
        html
    )

    posts = []

    for chunk in chunks[1:]:
        parser = MessageParser()
        parser.feed(chunk)

        text = " ".join(" ".join(parser.parts).split())

        link_match = re.search(
            r'<a class="tgme_widget_message_date" href="([^"]+)"',
            chunk
        )

        if not text or not link_match:
            continue

        link = link_match.group(1)

        posts.append({
            "text": text,
            "link": link,
            "channel": channel
        })

    return posts

def relevant(text):
    text = text.lower()

    has_waiter = any(word in text for word in KEYWORDS)
    has_event = any(word in text for word in EVENT_WORDS)

    return has_waiter or has_event

def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    data = json.dumps({
        "chat_id": CHAT_ID,
        "text": text
    }).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read())

    if not result.get("ok"):
        raise RuntimeError("Помилка надсилання Telegram")

def main():
    if not BOT_TOKEN or not CHAT_ID:
        raise RuntimeError("Не налаштовано BOT_TOKEN або CHAT_ID")

    found = {}

    for channel in CHANNELS:
        try:
            posts = get_posts(channel)

            for post in posts:
                if relevant(post["text"]):
                    found[post["link"]] = post

        except Exception as error:
            print(f"Помилка каналу {channel}: {error}")

    if not found:
        send_message(
            "🔎 Перевірив відкриті Telegram-канали. "
            "Відповідних оголошень поки не знайшов."
        )
        return

    send_message(
        f"🍽️ Знайдено оголошень: {len(found)}"
    )

    for post in list(found.values())[:15]:
        message = (
            f"🍽️ Оголошення з @{post['channel']}\n\n"
            f"{post['text'][:2500]}\n\n"
            f"🔗 {post['link']}"
        )

        send_message(message)

if __name__ == "__main__":
    main()
