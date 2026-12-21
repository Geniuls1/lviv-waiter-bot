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

# Публічні канали, орієнтовані саме на вакансії Львова.
CHANNELS = [
    "waiters_lviv",
    "lvivjob",
    "jobslviv",
]

WAITER_KEYWORDS = [
    "офіціант", "официант", "офіціантка", "официантка",
    "офіціантом", "официантом", "офіціантів", "официантов",
    "офіціантки", "официантки", "waiter", "waitress",
    "waiters", "waitresses",
]

# Тип підробітку: слова події враховуються лише разом із посадою офіціанта.
GIG_KEYWORDS = [
    "підробіт", "разова зміна", "разові зміни", "підміна",
    "на зміну", "погодинно", "на день", "на один день",
    "кейтеринг", "кейтереринг", "кейтерінг", "catering",
    "виїзне обслуговування", "виїзний банкет",
    "обслуговування заходу", "банкет", "банкети",
    "бенкет", "бенкети", "весілля", "весільн", "свадьб",
    "день народження", "дні народження", "дня народження",
    "корпоратив", "фуршет", "кава-брейк", "конференція",
    "конференції", "обслуговування подій", "івент", "event",
    "на виїзд", "на выезд",
]

# Явно відкидаємо оголошення з іншими містами, якщо вони названі в тексті.
OTHER_CITIES = [
    "київ", "киев", "kyiv", "одеса", "одесса", "odesa",
    "харків", "харьков", "kharkiv", "дніпро", "днепр",
    "dнийпро", "запоріжжя", "запорожье", "ужгород",
    "івано-франківськ", "ивано-франковск", "тернопіль",
    "тернополь", "рівне", "ровно", "луцьк", "луцк",
    "чернівці", "черновцы", "вінниця", "винница",
    "полтава", "черкаси", "черкассы", "житомир",
    "миколаїв", "николаев", "херсон", "сумі", "сумы",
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
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "ids": list(state["ids"])[-MAX_SEEN:],
            "hashes": list(state["hashes"])[-MAX_SEEN:],
        }, f, ensure_ascii=False)


def get_page(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; LvivWaiterBot/1.0)"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="ignore")


def clean_html(value):
    value = re.sub(r"<script.*?</script>|<style.*?</style>", " ", value or "", flags=re.S | re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(unescape(value).split())


def parse_post_date(chunk):
    match = re.search(r'<time[^>]+datetime=["\']([^"\']+)["\']', chunk, re.I)
    if match:
        try:
            dt = datetime.fromisoformat(match.group(1).replace("Z", "+00:00"))
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        except ValueError:
            pass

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
    has_waiter_role = any(word in low for word in WAITER_KEYWORDS)
    if not has_waiter_role:
        return False

    # Канали в списку мають львівську тематику. Якщо автор явно вказав інше місто,
    # вакансію відкидаємо, щоб не надсилати роботу поза Львовом.
    if any(city in low for city in OTHER_CITIES):
        return False

    return True


def gig_type(text):
    low = text.lower()
    matches = [word for word in GIG_KEYWORDS if word in low]
    return ", ".join(matches[:4]) if matches else "зміна офіціанта"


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
            "gig_type": gig_type(text),
        })
    return posts


def send_message(text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    delivered = False
    for chat_id in CHAT_IDS:
        data = json.dumps({
            "chat_id": chat_id,
            "text": text[:4000],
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
                    found.setdefault(post["hash"], post)
            print(f"Telegram @{channel}: свіжих вакансій офіціанта {len(posts)}")
        except Exception as error:
            print(f"Помилка Telegram @{channel}: {error}")

    jobs = sorted(found.values(), key=lambda x: x["posted_at"], reverse=True)
    if not jobs:
        print("Нових вакансій офіціанта у Львові за останні 24 години немає.")
        return

    sent = 0
    for job in jobs[:25]:
        message = (
            "🆕 ПІДРОБІТОК ОФІЦІАНТОМ У ЛЬВОВІ (до 24 годин)\n\n"
            f"📌 {job['text'][:2600]}\n\n"
            f"🏷 Формат: {job['gig_type']}\n"
            f"🕒 Опубліковано: {job['posted_at']} UTC\n"
            f"📣 Джерело: {job['source']}\n"
            f"🔗 {job['link']}"
        )
        if send_message(message):
            state["ids"].add(job["id"])
            state["hashes"].add(job["hash"])
            sent += 1

    save_state(state)
    print(f"Надіслано нових унікальних вакансій офіціанта у Львові: {sent}")


if __name__ == "__main__":
    main()
