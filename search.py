import os
import re
import json
import hashlib
from difflib import SequenceMatcher
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from email.utils import parsedate_to_datetime

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_IDS = list(dict.fromkeys(x.strip() for x in (os.getenv("CHAT_IDS") or os.getenv("CHAT_ID") or "").split(",") if x.strip()))

# Канали з вакансіями, підробітками та роботою у Львові.
# Недоступний або приватний канал просто дасть помилку в логах, пошук інших триватиме.
CHANNELS = [
    "waiters_lviv",
    "lvivjob",
    "jobslviv",
    "robota_lviv_ua",
    "lviv_beejob",
    "your_work_lviv",
    "vakansii_lviv_ua",
]

# Шукаймо легкі зміни у сфері обслуговування: офіціант — пріоритет,
# також посудомийка та суміжні неважкі ролі на подіях.
ROLE_GROUPS = {
    "Офіціант": [
        "офіціант", "официант", "офіціантка", "официантка",
        "офіціантом", "официантом", "waiter", "waitress",
    ],
    "Посудомийка": [
        "посудомий", "посудомой", "мийник посуду", "мойщик посуды",
        "dishwasher",
    ],
    "Легкий персонал заходів": [
        "ранер", "раннер", "runner", "хостес", "hostess",
        "помічник офіціанта", "помощник официанта",
        "персонал на банкет", "персонал на захід", "персонал на мероприятие",
        "працівник залу", "помічник у зал", "помощник в зал",
    ],
}

HEAVY_WORK_EXCLUSIONS = [
    "вантажник", "грузчик", "різноробоч", "разнорабоч",
    "будівельник", "строитель", "демонтаж", "складська робота",
    "складской работник", "важка фізична робота", "тяжелый физический труд",
]

# Тип підробітку: слова події враховуються лише разом із посадою офіціанта.
GIG_KEYWORDS = [
    "підробіт", "разова зміна", "разові зміни", "підміна",
    "на зміну", "погодинно", "на день", "на 1 день", "на один день",
    "кейтеринг", "кейтереринг", "кейтерінг", "catering",
    "виїзне обслуговування", "виїзний банкет",
    "обслуговування заходу", "банкет", "банкети",
    "бенкет", "бенкети", "весілля", "весільн", "свадьб",
    "день народження", "дні народження", "дня народження",
    "корпоратив", "фуршет", "кава-брейк", "конференція",
    "конференції", "обслуговування подій", "івент", "event",
    "на виїзд", "на выезд", "заміна", "замена", "підміна", "подмена",
    "на завтра", "сьогодні", "сегодня", "терміново", "срочно", "на кілька змін",
    "на вихідні", "на выходные", "за зміну", "за день", "щоденна оплата",
    "оплата щодня", "на кілька днів", "на несколько дней",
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
MAX_AGE = timedelta(hours=48)
MAX_SEEN = 12000


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
            return {
                "ids": set(state.get("ids", [])),
                "hashes": set(state.get("hashes", [])),
                "samples": list(state.get("samples", [])),
            }
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        return {"ids": set(), "hashes": set(), "samples": []}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "ids": list(state["ids"])[-MAX_SEEN:],
            "hashes": list(state["hashes"])[-MAX_SEEN:],
            "samples": state.get("samples", [])[-1500:],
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
    has_target_role = any(
        word in low
        for words in ROLE_GROUPS.values()
        for word in words
    )
    if not has_target_role:
        return False

    # Не надсилаємо важку фізичну роботу, навіть якщо в тексті є слово
    # "офіціант" або "підробіток".
    if any(word in low for word in HEAVY_WORK_EXCLUSIONS):
        return False

    # Канали в списку мають львівську тематику. Якщо автор явно вказав інше місто,
    # вакансію відкидаємо, щоб не надсилати роботу поза Львовом.
    if any(city in low for city in OTHER_CITIES):
        return False

    # Event jobs (weddings, banquets, birthdays) are accepted as freelance
    # even when the word "підробіток" is absent from the announcement.
    if not any(word in low for word in GIG_KEYWORDS):
        return False

    return True


def role_type(text):
    low = text.lower()
    for label, words in ROLE_GROUPS.items():
        if any(word in low for word in words):
            return label
    return "Персонал заходу"


def gig_type(text):
    low = text.lower()
    matches = [word for word in GIG_KEYWORDS if word in low]
    return ", ".join(matches[:4]) if matches else "разова зміна"


def normalized_text(text):
    value = (text or "").lower()
    value = re.sub(r"https?://\S+|t\.me/\S+", " ", value)
    value = re.sub(r"@\w+", " ", value)
    value = re.sub(r"\\+?\d[\d\\s()\\-]{7,}\d", " ", value)
    value = re.sub(r"[^0-9a-zа-яіїєґ]+", " ", value)
    return " ".join(value.split())


def similar_post(left, right):
    a, b = normalized_text(left), normalized_text(right)
    if not a or not b:
        return False
    if a == b:
        return True
    ratio = SequenceMatcher(None, a, b).ratio()
    a_words, b_words = set(a.split()), set(b.split())
    overlap = len(a_words & b_words) / max(1, len(a_words | b_words))
    return ratio >= 0.90 or overlap >= 0.88


def fingerprint(text):
    return hashlib.sha256(normalized_text(text).encode("utf-8")).hexdigest()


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
            "role_type": role_type(text),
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
                duplicate = (
                    post["id"] in state["ids"]
                    or post["hash"] in state["hashes"]
                    or any(similar_post(post["text"], sample) for sample in state.get("samples", [])[-1500:])
                    or any(similar_post(post["text"], old["text"]) for old in found.values())
                )
                if not duplicate:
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
            "🆕 ПІДРОБІТОК У ЛЬВОВІ (до 24 годин)\n\n"
            f"📌 {job['text'][:2600]}\n\n"
            f"👩‍🍳 Тип роботи: {job['role_type']}\n"
            f"🏷 Формат: {job['gig_type']}\n"
            f"🕒 Опубліковано: {job['posted_at']} UTC\n"
            f"📣 Джерело: {job['source']}\n"
            f"🔗 {job['link']}"
        )
        if send_message(message):
            state["ids"].add(job["id"])
            state["hashes"].add(job["hash"])
            state.setdefault("samples", []).append(normalized_text(job["text"]))
            sent += 1

    save_state(state)
    print(f"Надіслано нових унікальних підробітків у Львові: {sent}")


if __name__ == "__main__":
    main()
