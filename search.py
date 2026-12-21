import os
import re
import json
import hashlib
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from email.utils import parsedate_to_datetime

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_IDS = [x for x in [os.getenv("CHAT_ID"), "538589412"] if x]

# Канали, які мають публічну історію постів і підходять для вакансій Львова.
CHANNELS = [
    "waiters_lviv",       # офіціанти, бармени, бариста
    "lvivjob",            # загальні вакансії
    "jobslviv",           # робота Львів, HoReCa та івенти
    "yerobotalv",         # робота Львів
    "vakansii_lviv_ua",   # актуальні вакансії Львова
    "robota_lviv_tut",    # вакансії та підробіток
]

KEYWORDS = [
    "офіціант", "официант", "офіціантка", "официантка",
    "ранер", "помічник офіціанта", "бармен", "бариста",
    "waiter", "waitress", "freelance", "фриланс", "фріланс",
    "підробіток", "разова зміна", "підміна", "на зміну",
    "банкет", "бенкет", "весілля", "весіль", "корпоратив",
    "фуршет", "кейтеринг", "івент", "event", "конференц",
    "промоутер", "хостес", "кухар", "помічник кухаря",
    "кур'єр", "курьер", "різнороб", "разова робота",
]

STATE_FILE = ".job_state.json"
MAX_AGE = timedelta(hours=24)
MAX_SEEN = 12000


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
            return {
                "ids": set(state.get("ids", [])),
                "hashes": set(state.get("hashes", [])),
            }
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        return {"ids": set(), "hashes": set()}


def save_state(state):
    data = {
        "ids": list(state["ids"])[-MAX_SEEN:],
        "hashes": list(state["hashes"])[-MAX_SEEN:],
    }
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def get_page(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; LvivJobBot/1.0)"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


def clean_html(value):
    value = re.sub(r"<script.*?</script>|<style.*?</style>", " ", value or "", flags=re.S | re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(unescape(value).split())


def parse_post_date(chunk):
    # Telegram додає ISO-дату в атрибут datetime елемента <time>.
    match = re.search(r'<time[^>]+datetime=["\']([^"\']+)["\']', chunk, re.I)
    if match:
        raw = match.group(1)
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except ValueError:
            pass

    # Резервний варіант для форматів із RFC 2822.
    match = re.search(r'<time[^>]+title=["\']([^"\']+)["\']', chunk, re.I)
    if match:
        try:
            dt = parsedate_to_datetime(match.group(1))
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except (TypeError, ValueError):
            pass
    return None


def relevant(text):
    low = text.lower()
    return any(word in low for word in KEYWORDS) and (
        "львів" in low or "львов" in low or "lviv" in low
        or any(word in low for word in ["офіціант", "официант", "бармен", "бариста", "банкет", "бенкет", "весіл", "фуршет", "кейтеринг", "івент", "фриланс", "фріланс"])
    )


def fingerprint(text):
    normalized = re.sub(r"[^0-9a-zа-яіїєґ]+", " ", text.lower())
    normalized = " ".join(normalized.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def telegram_posts(channel, now):
    html = get_page(f"https://t.me/s/{channel}")
    chunks = re.split(r'<div class="tgme_widget_message_wrap', html)
    posts = []

    for chunk in chunks[1:]:
        text_match = re.search(
            r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
            chunk, re.S | re.I
        )
        link_match = re.search(
            r'<a class="tgme_widget_message_date" href="([^"]+)"',
            chunk, re.I
        )
        if not text_match or not link_match:
            continue

        posted_at = parse_post_date(chunk)
        # Якщо дата відсутня, не ризикуємо надсилати застарілу вакансію.
        if posted_at is None or now - posted_at > MAX_AGE or posted_at > now + timedelta(minutes=5):
            continue

        text = clean_html(text_match.group(1))
        if not relevant(text):
            continue

        link = unescape(link_match.group(1))
        message_id = link.rstrip("/").split("/")[-1]
        posts.append({
            "text": text,
            "link": link,
            "source": f"@{channel}",
            "posted_at": posted_at.isoformat(),
            "id": f"{channel}:{message_id}",
            "hash": fingerprint(text),
        })
    return posts


def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    delivered = False
    for chat_id in CHAT_IDS:
        data = json.dumps({
            "chat_id": chat_id, "text": text[:4000],
            "disable_web_page_preview": True,
        }).encode("utf-8")
        request = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read())
            delivered = delivered or bool(result.get("ok"))
        except Exception as error:
            print(f"Не вдалося надіслати для ID {chat_id}: {error}")
    return delivered


def main():
    if not BOT_TOKEN or not CHAT_IDS:
        raise RuntimeError("Не налаштовано BOT_TOKEN або CHAT_ID")

    now = datetime.now(timezone.utc)
    state = load_state()
    found = {}

    for channel in CHANNELS:
        try:
            posts = telegram_posts(channel, now)
            for post in posts:
                if post["id"] not in state["ids"] and post["hash"] not in state["hashes"]:
                    # Текстовий fingerprint прибирає копії вакансій з різних каналів.
                    found.setdefault(post["hash"], post)
            print(f"Telegram @{channel}: свіжих релевантних постів {len(posts)}")
        except Exception as error:
            print(f"Помилка Telegram @{channel}: {error}")

    jobs = sorted(found.values(), key=lambda x: x["posted_at"], reverse=True)
    if not jobs:
        print("Нових вакансій за останні 24 години немає.")
        return

    sent = 0
    for job in jobs[:25]:
        message = (
            "🆕 СВІЖА ВАКАНСІЯ (до 24 годин)\n\n"
            f"📌 {job['text'][:2800]}\n\n"
            f"🕒 Опубліковано: {job['posted_at']} UTC\n"
            f"📣 Джерело: {job['source']}\n"
            f"🔗 {job['link']}"
        )
        if send_message(message):
            state["ids"].add(job["id"])
            state["hashes"].add(job["hash"])
            sent += 1

    save_state(state)
    print(f"Надіслано нових унікальних вакансій: {sent}")


if __name__ == "__main__":
    main()
