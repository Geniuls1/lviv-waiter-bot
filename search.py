
import os
import re
import json
import urllib.request
from urllib.parse import urljoin
from html import unescape

BOT_TOKEN = os.getenv("BOT_TOKEN")

CHAT_IDS = [
    os.getenv("CHAT_ID"),
    "538589412",
]

CHANNELS = [
    "waiters_lviv",
    "lvivjob",
    "jobslviv",
    "yerobotalv",
    "joblviv",
]

SITES = {
    "Work.ua": "https://www.work.ua/jobs-lviv-%D0%BE%D1%84%D1%96%D1%86%D1%96%D0%B0%D0%BD%D1%82/",
    "Robota.ua": "https://robota.ua/zapros/ofitsiant/lviv",
}

KEYWORDS = [
    "офіціант", "официант", "офіціантка",
    "официантка", "ранер", "помічник офіціанта",
    "бармен-офіціант", "waiter", "waitress",
    "банкет", "весілля", "корпоратив", "фуршет",
    "підміна офіціанта", "офіціант на захід",
]


def get_page(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


def clean_html(html):
    html = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    html = re.sub(r"<style.*?</style>", " ", html, flags=re.S)
    html = re.sub(r"<[^>]+>", " ", html)
    return " ".join(unescape(html).split())


def relevant(text):
    text = text.lower()
    return any(word in text for word in KEYWORDS)


def telegram_posts(channel):
    html = get_page(f"https://t.me/s/{channel}")
    chunks = re.split(
        r'<div class="tgme_widget_message_wrap',
        html
    )
    posts = []

    for chunk in chunks[1:]:
        text_match = re.search(
            r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
            chunk,
            re.S
        )
        link_match = re.search(
            r'<a class="tgme_widget_message_date" href="([^"]+)"',
            chunk
        )

        if not text_match or not link_match:
            continue

        text = clean_html(text_match.group(1))
        link = unescape(link_match.group(1))

        if relevant(text):
            posts.append((text, link, f"Telegram @{channel}"))

    return posts


def site_posts(name, url):
    html = get_page(url)
    posts = []
    seen = set()

    for match in re.finditer(
        r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        html,
        re.S
    ):
        link, raw_text = match.groups()
        text = clean_html(raw_text)

        if not relevant(text) or len(text) < 5:
            continue

        link = urljoin(url, unescape(link))

        if not link.startswith("http") or link in seen:
            continue

        seen.add(link)
        posts.append((text, link, name))

    return posts[:10]


def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    for chat_id in CHAT_IDS:
        if not chat_id:
            continue

        data = json.dumps({
            "chat_id": chat_id,
            "text": text[:4000]
        }).encode("utf-8")

        request = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read())

            if not result.get("ok"):
                print(f"Telegram помилка для ID {chat_id}")

        except Exception as error:
            print(f"Не вдалося надіслати для ID {chat_id}: {error}")


def main():
    if not BOT_TOKEN or not any(CHAT_IDS):
        raise RuntimeError("Не налаштовано BOT_TOKEN або CHAT_ID")

    found = {}

    for channel in CHANNELS:
        try:
            posts = telegram_posts(channel)

            for post in posts:
                found[post[1]] = post

            print(f"Telegram @{channel}: знайдено {len(posts)}")

        except Exception as error:
            print(f"Помилка Telegram @{channel}: {error}")

    for name, url in SITES.items():
        try:
            posts = site_posts(name, url)

            for post in posts:
                found[post[1]] = post

            print(f"{name}: знайдено {len(posts)}")

        except Exception as error:
            print(f"Помилка {name}: {error}")

    if not found:
        send_message(
            "🔎 Відповідних оголошень поки не знайдено."
        )
        return

    send_message(f"🍽️ Знайдено оголошень: {len(found)}")

    for text, link, source in list(found.values())[:25]:
        send_message(
            f"🍽️ {source}\n\n{text[:2500]}\n\n🔗 {link}"
        )


if __name__ == "__main__":
    main()
