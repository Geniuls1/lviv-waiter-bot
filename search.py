import os
import re
import json
import hashlib
import urllib.request
from datetime import datetime, timedelta, timezone
from html import unescape
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

BOT_TOKEN = os.getenv("BOT_TOKEN")
CONFIGURED_CHAT_IDS = [x.strip() for x in (os.getenv("CHAT_IDS") or os.getenv("CHAT_ID", "")).split(",") if x.strip()]
# Додатковий отримувач, якого попросив додати власник бота.
CHAT_IDS = list(dict.fromkeys(CONFIGURED_CHAT_IDS + ["538589412"]))

# Публічні Telegram-джерела Львова: тематичний канал, загальні канали
# вакансій та відкриті групи/чати. Частина груп може не віддавати preview
# через t.me/s; такі джерела будуть явно позначені в логах як недоступні.
CHANNELS = [
    "waiters_lviv",          # вакансії офіціантів / барменів / бариста
    "lvivjob",               # Робота Львів | Вакансії
    "jobslviv",              # Робота Львів (великі вакансійні канали)
    "yerobotalv",            # Є робота! | Львів
    "rabota_lvovq",          # Робота у Львові
    "lvov_rabota_robotaq",   # чат Львів Вакансії
    "joblviv",               # чат Робота Львів
    "work_job_lviv",         # Робота Львів | Західна Україна
    "Robota_Lviv_Jobs",      # Робота Львів ⚡ Вакансії
    "Lviv_robota",           # Робота у Львові
    "lvivrobota_ua",         # Робота Львів
    "lvivworkup",            # Робота Львів | Вакансії
    "rob0ta_Lviv",           # Робота | Вакансії | Львів
    "LVIVCITY_robota",       # Робота | Львів
    "robota_lviv_vacancy",   # RobotaV — Telegram + сайт
    "robota_lviv_ua",
    "lviv_beejob",
    "your_work_lviv",
    "vakansii_lviv_ua",
]

WEB_SOURCES = [
    ("Robota.ua", "https://robota.ua/ua/zapros/ofitsiant/lviv"),
    ("RobotaV", "https://robotav.lviv.ua/vacancies/c/hrf/"),
]

WAITER_KEYWORDS = [
    "офіціант", "официант", "офіціантка", "официантка",
    "офіціантом", "официантом", "офіціантів", "официантов",
    "офіціантки", "официантки", "waiter", "waitress",
    "waiters", "waitresses", "помічник офіціанта", "помічник официанта",
    "ранер", "раннер", "runner", "працівник залу",
]

# Додаткові прийнятні підробітки. Не включати важку фізичну працю.
HOSTESS_KEYWORDS = ["хостес", "hostess", "адміністратор залу", "зустріч гостей"]
CLEANING_ONLY_KEYWORDS = ["працівник прибирання", "працівниця прибирання", "прибиральник",
                          "прибиральниця", "клінінг", "клининг", "покоївка", "горничная",
                          "господиня", "домробітниця"]
DISHWASHER_KEYWORDS = ["мийник посуду", "мийниця посуду", "миття посуду",
                       "посудомийник", "посудомийниця", "посудомийка",
                       "мойщик посуды", "мойщица посуды", "dishwasher"]
AUXILIARY_KEYWORDS = HOSTESS_KEYWORDS + DISHWASHER_KEYWORDS

# Формулювання вакансій персоналу на подіях, де слово "офіціант"
# може бути відсутнє. Приймаємо їх лише за явної згадки обслуговування/персоналу.
EVENT_ROLE_KEYWORDS = [
    "персонал на банкет", "персонал на бенкет", "персонал на весіл",
    "персонал на кейтеринг", "персонал на фуршет",
    "працівник на банкет", "працівники на банкет",
    "працівник на бенкет", "працівники на бенкет",
    "працівник на кейтеринг", "працівники на кейтеринг",
    "працівник на фуршет", "працівники на фуршет",
    "персонал для обслуговування", "персонал на захід",
    "персонал на захід", "обслуговування банкетів",
    "обслуговування бенкетів", "обслуговування весіль",
    "обслуговування фуршетів", "обслуговування корпоративів",
    "працівник залу на захід", "працівники залу на захід",
    "помічник на банкет", "помічниця на банкет",
    "помічник на кейтеринг", "помічниця на кейтеринг",
]
FLEXIBLE_SHIFT_KEYWORDS = [
    "підробіт", "разова зміна", "разові зміни", "підміна",
    "на одну зміну", "на одну смену", "на вихідні", "на выходные",
    "субота", "неділя", "вечірня зміна", "на кілька годин",
    "погодинна оплата", "погодинно", "терміново потріб",
    "терміново требуется", "додаткова зміна", "на день",
    "на один день", "на свята", "тимчасова робота",
]
HEAVY_WORK_KEYWORDS = ["вантажник", "вантаження", "розвантаження", "будівельник",
                       "різноробочий", "важка фізична праця", "перенесення меблів"]

EVENT_KEYWORDS = [
    "банкет", "банкети", "бенкет", "бенкети", "весілля", "весільн", "свадьб",
    "день народження", "дні народження", "дня народження", "кейтеринг",
    "кейтереринг", "кейтерінг", "catering", "корпоратив", "фуршет",
    "кава-брейк", "конференція", "конференції", "обслуговування заходу",
    "обслуговування подій", "івент", "event", "виїзне обслуговування",
    "виїзний банкет",
]


# Тип підробітку: слова події враховуються лише разом із посадою офіціанта.
GIG_KEYWORDS = [
    "підробіт", "разова зміна", "разові зміни", "підміна",
    "на зміну", "погодинно", "на день", "на один день",
    "на вихідні", "на выходные", "субота", "неділя",
    "вечірня зміна", "на кілька годин", "погодинна оплата",
    "терміново потріб", "додаткова зміна", "на свята",
    "тимчасова робота", "кейтеринг", "кейтереринг", "кейтерінг", "catering",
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
MAX_AGE = timedelta(hours=48)
MAX_SEEN = 12000
BACKFILL_CHAT_ID = "538589412"
BACKFILL_LOCAL_DATE = "2026-12-25"


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        state = {}

    deliveries = {}
    for chat_id, delivery in state.get("deliveries", {}).items():
        deliveries[str(chat_id)] = {
            "ids": set(delivery.get("ids", [])),
            "hashes": set(delivery.get("hashes", [])),
        }

    # Старий спільний стан переносимо на перший чат (власника бота).
    # Інші чати отримають вакансії, які раніше могли бути пропущені.
    if not deliveries and CHAT_IDS:
        deliveries[CHAT_IDS[0]] = {
            "ids": set(state.get("ids", [])),
            "hashes": set(state.get("hashes", [])),
        }

    for chat_id in CHAT_IDS:
        deliveries.setdefault(chat_id, {"ids": set(), "hashes": set()})
    return {"deliveries": deliveries, "backfills": set(state.get("backfills", []))}


def is_backfill_post(post):
    try:
        posted = datetime.fromisoformat(post["posted_at"].replace("Z", "+00:00"))
        return posted.astimezone(ZoneInfo("Europe/Kyiv")).date().isoformat() == BACKFILL_LOCAL_DATE
    except (KeyError, ValueError):
        return False


def already_delivered_to_all(post, state):
    if is_backfill_post(post) and BACKFILL_CHAT_ID not in state["backfills"]:
        return False
    return all(
        post["id"] in state["deliveries"][chat_id]["ids"]
        or post["hash"] in state["deliveries"][chat_id]["hashes"]
        for chat_id in CHAT_IDS
    )


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "deliveries": {
                chat_id: {
                    "ids": list(delivery["ids"])[-MAX_SEEN:],
                    "hashes": list(delivery["hashes"])[-MAX_SEEN:],
                }
                for chat_id, delivery in state["deliveries"].items()
            },
            "backfills": list(state.get("backfills", set())),
        }, f, ensure_ascii=False)


def get_page(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; LvivWaiterBot/1.0)"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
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


def contains_city_name(text, city):
    # Межі слів не дають відкидати пост через випадковий збіг усередині іншого слова.
    pattern = rf"(?<![0-9a-zа-яіїєґ]){re.escape(city)}(?![0-9a-zа-яіїєґ])"
    return re.search(pattern, text, re.I) is not None


def relevant(text):
    low = text.lower()
    has_waiter_role = any(word in low for word in WAITER_KEYWORDS)
    has_auxiliary_role = any(word in low for word in AUXILIARY_KEYWORDS)
    has_event_role = any(word in low for word in EVENT_ROLE_KEYWORDS)
    if not (has_waiter_role or has_auxiliary_role or has_event_role):
        return False

    # Не плутати господиню/прибиральницю з хостес або персоналом залу.
    has_cleaning_only_title = any(word in low for word in CLEANING_ONLY_KEYWORDS)
    if has_cleaning_only_title and not (has_waiter_role or has_event_role or any(word in low for word in DISHWASHER_KEYWORDS)):
        return False

    # Не підсовувати важку фізичну роботу як альтернативу для хостес/миття посуду.
    if has_auxiliary_role and any(word in low for word in HEAVY_WORK_KEYWORDS):
        return False

    # Канали в списку мають львівську тематику. Інше місто відкидаємо лише
    # коли його назву знайдено як окреме слово/фразу, а не частину іншого слова.
    mentions_other_city = any(contains_city_name(low, city) for city in OTHER_CITIES)
    mentions_lviv = any(marker in low for marker in ("львів", "львов", "lviv"))
    if mentions_other_city and not mentions_lviv:
        return False
    return True


def job_category(text):
    low = text.lower()
    has_waiter_role = any(word in low for word in WAITER_KEYWORDS)
    has_event_role = any(word in low for word in EVENT_ROLE_KEYWORDS)
    has_event = any(word in low for word in EVENT_KEYWORDS)
    has_flexible_shift = any(word in low for word in GIG_KEYWORDS + FLEXIBLE_SHIFT_KEYWORDS)
    if (has_waiter_role or has_event_role) and (has_event or has_flexible_shift or has_event_role):
        return "підробіток / захід / разова зміна", 0
    if has_waiter_role:
        return "постійна або звичайна робота офіціанта", 3
    if any(word in low for word in HOSTESS_KEYWORDS):
        return "хостес", 1
    if any(word in low for word in DISHWASHER_KEYWORDS):
        return "миття посуду", 2
    return "інший підробіток", 2


def gig_type(text):
    low = text.lower()
    category, _ = job_category(text)
    matches = [word for word in GIG_KEYWORDS + FLEXIBLE_SHIFT_KEYWORDS if word in low]
    if category == "хостес":
        return "хостес / підробіток"
    if category == "миття посуду":
        return "миття посуду / підробіток"
    return ", ".join(matches[:4]) if matches else category


def priority_rank(post):
    return job_category(post.get("text", ""))[1]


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
        is_relevant = relevant(text)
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
            "is_relevant": is_relevant,
        })
    return posts



def recent_web_post(text):
    """Conservative recency check for public job-board result cards."""
    low = text.lower()
    if re.search(r"\b(?:вчора|позавчора|тиждень|тижні|день тому|дні тому)\b", low):
        return False
    if re.search(r"\b\d+\s*(?:год|год\.|години|годин|хв|хвилин)\s*(?:тому|назад)", low):
        return True
    return any(marker in low for marker in ("сьогодні", "щойно", "today", "just now"))


def web_job_posts(source, page_url, now):
    """Extract recent waiter-role cards from public search pages."""
    html = get_page(page_url)
    posts = []
    anchors = list(re.finditer(
        r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        html, re.S | re.I
    ))
    for index, match in enumerate(anchors):
        href, anchor_html = match.group(1), match.group(2)
        absolute_url = urljoin(page_url, unescape(href))
        if source == "Robota.ua" and "robota.ua" not in absolute_url:
            continue
        if source == "RobotaV" and "/vacancies/" not in absolute_url:
            continue

        start = match.start()
        segment_html = anchor_html
        card_text = clean_html(segment_html)
        if len(card_text) < 8 or not recent_web_post(card_text):
            continue
        if not relevant(card_text):
            continue

        text = card_text[:2400]
        posts.append({
            "text": text,
            "link": absolute_url,
            "source": source,
            "posted_at": now.isoformat(),
            "id": f"{source}:{absolute_url}",
            "hash": fingerprint(text),
            "gig_type": gig_type(text),
            "is_relevant": True,
        })
    unique = {}
    for post in posts:
        unique[post["link"]] = post
    return list(unique.values())


def send_message(chat_id, text):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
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
        if result.get("ok"):
            print(f"Telegram: успішна доставка в чат {chat_id}.")
            return True
        print(
            f"Telegram відхилив надсилання в чат {chat_id}: "
            f"error_code={result.get('error_code')}; "
            f"description={result.get('description', 'невідома помилка')}"
        )
    except Exception as error:
        # Не виводимо URL запиту: він містить секретний BOT_TOKEN.
        reason = getattr(error, "reason", None)
        print(
            f"Помилка надсилання в чат {chat_id}: {type(error).__name__}; "
            f"причина={type(reason).__name__ if reason else 'невідома'}"
        )
    return False


def main():
    if not BOT_TOKEN or not CHAT_IDS:
        raise RuntimeError("Не налаштовано BOT_TOKEN або CHAT_ID")

    now = datetime.now(timezone.utc)
    state = load_state()
    found = {}
    successful_channels = 0
    successful_web_sources = 0
    channel_errors = 0
    web_source_errors = 0
    relevant_total = 0
    duplicate_ids = 0
    duplicate_hashes = 0

    for channel in CHANNELS:
        try:
            posts = telegram_posts(channel, now)
            successful_channels += 1
            relevant_posts = [post for post in posts if post["is_relevant"]]
            relevant_total += len(relevant_posts)
            print(
                f"ДІАГНОСТИКА @{channel}: у вікні 24 год — {len(posts)} постів; "
                f"підходять за ключовими словами — {len(relevant_posts)}."
            )

            for post in posts:
                if not post["is_relevant"]:
                    low_text = post["text"].lower()
                    if not any(word in low_text for word in WAITER_KEYWORDS + AUXILIARY_KEYWORDS + EVENT_ROLE_KEYWORDS):
                        reason = "не знайдено ключового слова прийнятної посади або персоналу заходу"
                    else:
                        reason = "у тексті вказано інше місто"
                    print(
                        f"ВІДФІЛЬТРОВАНО @{channel} ({reason}): "
                        f"{post['text'][:180]!r}; посилання: {post['link']}"
                    )
                    continue

                if already_delivered_to_all(post, state):
                    duplicate_ids += 1
                    reason = "ID вже є у стані"
                elif post["hash"] in found:
                    duplicate_hashes += 1
                    reason = "текст уже надсилався або повторюється в іншому каналі"
                else:
                    found[post["hash"]] = post
                    print(
                        f"НОВИЙ КАНДИДАТ @{channel}: {post['text'][:220]!r}; "
                        f"дата: {post['posted_at']}; посилання: {post['link']}"
                    )
                    continue

                print(
                    f"ДУБЛЬ @{channel} ({reason}): {post['text'][:180]!r}; "
                    f"посилання: {post['link']}"
                )
        except Exception as error:
            channel_errors += 1
            print(f"ПОМИЛКА ЧИТАННЯ @{channel}: {type(error).__name__}: {error}")

    for source, page_url in WEB_SOURCES:
        try:
            posts = web_job_posts(source, page_url, now)
            successful_web_sources += 1
            print(
                f"ДІАГНОСТИКА {source}: сторінку прочитано; "
                f"свіжих релевантних вакансій — {len(posts)}."
            )
            for post in posts:
                if already_delivered_to_all(post, state):
                    duplicate_ids += 1
                    print(f"ДУБЛЬ {source} (вже доставлено всім чатам): {post['text'][:160]!r}; {post['link']}")
                elif post["hash"] in found:
                    duplicate_hashes += 1
                    print(f"ДУБЛЬ {source} (повтор тексту): {post['text'][:160]!r}; {post['link']}")
                else:
                    found[post["hash"]] = post
                    print(f"НОВИЙ КАНДИДАТ {source}: {post['text'][:180]!r}; {post['link']}")
        except Exception as error:
            web_source_errors += 1
            print(f"ПОМИЛКА ЧИТАННЯ {source}: {type(error).__name__}: {error}")

    total_sources = len(CHANNELS) + len(WEB_SOURCES)
    successful_sources = successful_channels + successful_web_sources
    total_errors = channel_errors + web_source_errors
    if successful_sources == 0:
        raise RuntimeError("Не вдалося прочитати жодне джерело; перевірте помилки вище.")

    jobs = sorted(
        found.values(),
        key=lambda x: (
            priority_rank(x),
            -datetime.fromisoformat(x["posted_at"].replace("Z", "+00:00")).timestamp(),
        ),
    )
    print(
        f"ПІДСУМОК ПОШУКУ: джерел прочитано {successful_sources}/{total_sources} "
        f"(Telegram {successful_channels}/{len(CHANNELS)}, сайти {successful_web_sources}/{len(WEB_SOURCES)}); "
        f"помилок {total_errors}; релевантних Telegram-постів {relevant_total}; "
        f"нових кандидатів {len(jobs)}; дублів за ID {duplicate_ids}; "
        f"дублів за текстом {duplicate_hashes}."
    )
    if not jobs:
        print(
            "Нічого не надіслано: нових унікальних вакансій під фільтри немає. "
            "Дивіться рядки ДУБЛЬ та ВІДФІЛЬТРОВАНО вище."
        )
        return

    delivered = 0
    failed = 0
    attempted = 0
    backfill_failed = False
    backfill_candidates = [job for job in jobs[:25] if is_backfill_post(job)]
    for job in jobs[:25]:
        message = (
            "🆕 ПІДРОБІТОК / РОБОТА У ЛЬВОВІ\n\n"
            f"📌 {job['text'][:2600]}\n\n"
            f"🏷 Категорія: {job['gig_type']}\n"
            f"🕒 {(('Опубліковано: ' + job['posted_at'] + ' UTC') if job['source'].startswith('@') else 'Знайдено під час останньої перевірки')}\n"
            f"📣 Джерело: {job['source']}\n"
            f"🔗 {job['link']}"
        )
        for chat_id in CHAT_IDS:
            recipient_state = state["deliveries"][chat_id]
            force_backfill = (
                chat_id == BACKFILL_CHAT_ID
                and is_backfill_post(job)
                and BACKFILL_CHAT_ID not in state["backfills"]
            )
            if not force_backfill and (job["id"] in recipient_state["ids"] or job["hash"] in recipient_state["hashes"]):
                continue
            attempted += 1
            if send_message(chat_id, message):
                recipient_state["ids"].add(job["id"])
                recipient_state["hashes"].add(job["hash"])
                delivered += 1
            else:
                failed += 1
                if chat_id == BACKFILL_CHAT_ID and is_backfill_post(job):
                    backfill_failed = True

    if backfill_candidates and not backfill_failed:
        state["backfills"].add(BACKFILL_CHAT_ID)
    save_state(state)
    print(
        f"ФІНАЛ: доставок {delivered}/{attempted}; помилок доставки {failed}. "
        "Стан збережено окремо для кожного Telegram-чату."
    )


if __name__ == "__main__":
    main()
