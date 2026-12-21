
import os
import json
import asyncio
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from html import unescape
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes
)

TOKEN = os.getenv("BOT_TOKEN")

SUBSCRIBERS_FILE = "subscribers.json"
SEEN_FILE = "seen.json"

SEARCH_QUERY = (
    '("офіціант" OR "официант") '
    '(Львів OR Львова) '
    '(підробіток OR вакансія OR зміна OR фриланс)'
)

KEYWORDS = [
    "офіціант", "официант", "офіціантка",
    "підробіток", "фриланс", "разова зміна",
    "робота", "вакансія"
]


def load_data(filename):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_data(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def clean_text(value):
    import re
    value = unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(value.split())


def find_jobs():
    params = urllib.parse.urlencode({
        "q": SEARCH_QUERY,
        "hl": "uk",
        "gl": "UA",
        "ceid": "UA:uk"
    })

    url = "https://news.google.com/rss/search?" + params

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        root = ET.fromstring(response.read())

    jobs = []

    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title"))
        description = clean_text(item.findtext("description"))
        link = item.findtext("link")
        date = item.findtext("pubDate")

        text = (title + " " + description).lower()

        if not any(word in text for word in KEYWORDS):
            continue

        if link:
            jobs.append({
                "title": title,
                "description": description[:500],
                "link": link,
                "date": date or "Дата не вказана"
            })

    return jobs


def job_message(job):
    return (
        "🍽️ НОВА МОЖЛИВА ВАКАНСІЯ\n\n"
        f"📌 {job['title']}\n\n"
        f"📝 {job['description']}\n\n"
        f"📅 {job['date']}\n\n"
        f"🔗 {job['link']}"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    subscribers = load_data(SUBSCRIBERS_FILE)

    if chat_id not in subscribers:
        subscribers.append(chat_id)
        save_data(SUBSCRIBERS_FILE, subscribers)

    keyboard = [
        [InlineKeyboardButton(
            "🔎 Знайти вакансії",
            callback_data="search"
        )],
        [InlineKeyboardButton(
            "🔔 Увімкнути сповіщення",
            callback_data="notifications"
        )]
    ]

    await update.message.reply_text(
        "Привіт! 👋\n\n"
        "Я шукаю підробіток офіціантом у Львові.\n\n"
        "🍽️ Разові зміни\n"
        "💰 Погодинна оплата\n"
        "📅 Робота на вихідні\n"
        "🔎 Фриланс у кафе та ресторанах\n\n"
        "Натисни кнопку нижче!",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def search_jobs(update, context):
    message = await update.effective_message.reply_text(
        "🔎 Шукаю вакансії у Львові..."
    )

    try:
        jobs = await asyncio.to_thread(find_jobs)

        seen = set(load_data(SEEN_FILE))
        new_jobs = []

        for job in jobs:
            job_id = job["link"]

            if job_id not in seen:
                new_jobs.append(job)
                seen.add(job_id)

        save_data(SEEN_FILE, list(seen)[-2000:])

        if not jobs:
            await message.edit_text(
                "Поки не знайшов оголошень. Спробуй пізніше."
            )
            return

        if not new_jobs:
            await message.edit_text(
                "Знайшов оголошення, але нових поки немає. "
                "Спробуй пізніше."
            )
            return

        await message.edit_text(
            f"✅ Знайшов нових оголошень: {len(new_jobs)}"
        )

        for job in new_jobs[:10]:
            await update.effective_chat.send_message(
                job_message(job),
                disable_web_page_preview=True
            )

    except Exception as error:
        print("Помилка пошуку:", error)
        await message.edit_text(
            "⚠️ Не вдалося виконати пошук. Спробуй пізніше."
        )


async def button_handler(update, context):
    query = update.callback_query
    await query.answer()

    if query.data == "search":
        await search_jobs(update, context)

    elif query.data == "notifications":
        await query.message.reply_text(
            "🔔 Сповіщення увімкнені! "
            "Я перевірятиму нові оголошення кожні 30 хвилин."
        )


async def automatic_search(context):
    subscribers = load_data(SUBSCRIBERS_FILE)

    try:
        jobs = await asyncio.to_thread(find_jobs)
        seen = set(load_data(SEEN_FILE))
        new_jobs = []

        for job in jobs:
            if job["link"] not in seen:
                new_jobs.append(job)
                seen.add(job["link"])

        save_data(SEEN_FILE, list(seen)[-2000:])

        for chat_id in subscribers:
            for job in new_jobs[:10]:
                try:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=job_message(job),
                        disable_web_page_preview=True
                    )
                except Exception as error:
                    print("Помилка надсилання:", error)

    except Exception as error:
        print("Помилка автоматичного пошуку:", error)


async def main():
    if not TOKEN:
        raise RuntimeError("Не знайдено BOT_TOKEN!")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("search", search_jobs))
    app.add_handler(CallbackQueryHandler(button_handler))

    app.job_queue.run_repeating(
        automatic_search,
        interval=1800,
        first=10
    )

    print("Бот запущений!")

    await app.initialize()
    await app.start()
    await app.updater.start_polling()

    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())


