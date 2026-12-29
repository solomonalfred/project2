"""Анонсы с последних публичных страниц Telegram-каналов."""

import re

from dates import moscow_date, post_dates

CHANNELS = ("postypashki_old", "hackathonsrus", "hackathons")
TELEGRAM = "https://t.me/"
SIGN_UP = re.compile(r"регистр|заявк|записаться|запись (?:на|до|открыта)|набор|набираем|"
                     r"отбор|для участия|отклик|дедлайн", re.I)


def posts(page, channel):
    messages = page.select(".tgme_widget_message[data-post]")
    if not messages:
        raise ValueError(f"Нет публичной ленты @{channel}")
    for message in messages:
        path = message["data-post"]
        body = message.select_one(".tgme_widget_message_text")
        time = message.select_one("time[datetime]")
        if not body or not time or not re.fullmatch(channel + r"/\d+", path):
            continue
        published = moscow_date(time["datetime"])
        for br in body.find_all("br"):
            br.replace_with("\n")
        text = body.get_text().replace("\xa0", " ").strip()
        # В подборках «Поступашек» пункты начинаются с 1️⃣, 2️⃣ и т. д.
        parts = re.split(r"(?m)^\s*\d\ufe0f?\u20e3", text)
        for part in (parts[1:] if len(parts) > 2 else [text]):
            lines = [re.sub(r"^(?:#\w+\s*)+", "", line.strip()) for line in part.splitlines()]
            lines = [line for line in lines if line]
            if lines:
                yield TELEGRAM + path, published, lines[0], "\n".join(lines)


def category(title, text, company, tech):
    if re.search(r"итоги|результаты|вебинар|лекция|стартовал|^(?:как|почему|зачем) ", title, re.I):
        return None
    if not SIGN_UP.search(text):
        return None
    if re.search(r"(?:регистрация|при[её]м заявок|набор) (?:уже )?(?:закрыт|заверш[её]н)", text, re.I):
        return None
    # В конце постов бывает подпись «мир хакатонов» даже у новостей и лекций.
    if re.search(r"\bхакатон(?:а|е|у|ом)?\b|\bhackathon\b", title, re.I):
        if tech.search(text) or re.search(r"\bкод[ау]?\b|алгоритм|прототип", text, re.I):
            return "Хакатон"
    if re.search(r"соревнован|чемпионат|конкурс|challenge|\bcup\b", title, re.I):
        if re.search(r"\b(ML|AI|ИИ|DS)\b|data science|машинн\w* обучен", text, re.I):
            return "ML-соревнование"
    if not tech.search(text):
        return None
    if company and re.search(r"стажировк|стаж[её]р|буткемп|bootcamp|internship", title, re.I):
        return "Стажировка"
    if re.search(r"\b(курс|курсы|школа|интенсив|course)\b", title, re.I):
        return "Курс"
    return None


def collect_channels(download, companies, tech, today):
    announcements = {}
    names = sorted(companies, key=lambda name: (-len(name), name))
    for channel in CHANNELS:
        page = download(TELEGRAM + "s/" + channel)
        for url, published, title, text in posts(page, channel):
            company = next((name for name in names
                            if re.search(rf"\b{re.escape(name)}(?:а|е)?\b", title, re.I)), None)
            kind = category(title, text, company, tech)
            if not kind:
                continue
            try:
                dates = post_dates(text, published)
            except ValueError:
                print("Некорректная дата в посте", url)
                continue
            if not dates.deadline and not dates.end:
                if dates.start and dates.start < today:
                    continue
                if not dates.start and (today - published).days > 30:
                    continue
            place = "Онлайн" if re.search(r"\bонлайн\b", text, re.I) else "—"
            title = re.sub(r"^[^\w«]+", "", title)[:120]
            # Повторный анонс в другом канале заменяем более свежим.
            key = kind, title.casefold()
            if key not in announcements or published > announcements[key][0]:
                row = kind, company or "—", title, place, dates
                announcements[key] = published, url, row
    return [(url, row) for _, url, row in announcements.values()]
