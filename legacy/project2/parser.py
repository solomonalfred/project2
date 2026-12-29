"""Сводка с Changellenge, ODS и Telegram. Запуск: python parser.py."""

import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from channels import CHANNELS, TELEGRAM, collect_channels
from dates import Dates, changellenge_dates
from ods import ODS, collect_ods

SITE = "https://changellenge.com"
REPORT = Path(__file__).with_name("report.md")
COMPANIES = {
    "Яндекс", "Yandex", "Сбер", "Сбербанк", "Т-Банк", "Т-ОБРАЗОВАНИЕ", "VK",
    "Ozon", "Ozon Tech", "МТС", "МТС Банк", "Авито", "Avito", "Альфа-Банк", "X5 Tech", "Т1",
}
TECH = re.compile(
    r"\b(ML|AI|DS|ИТ|IT|ИИ|NLP|QA|AQA|GO|LLMs?|SQL|кодинг)\b|data scien|machine learning|"
    r"deep learning|анализ данных|нейросет|mlops|gigachat|программист|"
    r"машинн\w* обучен|искусственн\w* интеллект|computer vision|аналитик\w* данных|"
    r"python|java|devops|backend|frontend|фронтенд|бэкенд|разработк|разработчик|программир|"
    r"тестирован|автоматизац|инженер\w* данных|big data|C#|C\+\+", re.I
)
HACK = re.compile(r"хакатон|hackathon|\bhack\b", re.I)
session = requests.Session()
retries = Retry(total=2, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
session.mount("https://", HTTPAdapter(max_retries=retries))


def download(url):
    print("Загрузка", url, flush=True)
    response = session.get(url, timeout=20, allow_redirects=False)
    response.raise_for_status()
    if response.is_redirect:
        target = urljoin(url, response.headers["Location"])
        if urlsplit(target).netloc != urlsplit(url).netloc or not target.startswith("https://"):
            raise ValueError(f"Внешнее перенаправление: {url}")
        response = session.get(target, timeout=20, allow_redirects=False)
        response.raise_for_status()
        if response.is_redirect:
            raise ValueError(f"Повторное перенаправление: {target}")
    return BeautifulSoup(response.content, "html.parser")


def link(tag):
    # Метки ?src=... у одной и той же карточки бывают разными.
    url = urlsplit(urljoin(SITE, tag["href"]))
    if url.scheme != "https" or not url.hostname:
        raise ValueError("Ожидалась HTTPS-ссылка")
    if url.hostname != "changellenge.com":
        # У внешней формы в query может быть номер регистрации.
        return quote(url.geturl(), safe=":/?%&=+#._~-")
    return SITE + quote(url.path, safe="/%-._~")


def event_cards(soup):
    cards = soup.select("article.event-card")
    if not cards and not soup.select_one(".events-grid"):
        raise ValueError("Не найден список мероприятий")
    for card in cards:
        info = card.select_one(".event-card__subtitle").get_text(" ", strip=True)
        company, _, kind = info.partition("•")
        company, kind = company.strip(), kind.strip()
        title = card.select_one(".event-card__title").get_text(strip=True)
        url = link(card.select_one(".event-card__link"))
        if not url.startswith(SITE + "/") and not TECH.search(card.get_text(" ", strip=True)):
            continue
        if HACK.search(kind + " " + title):
            yield "Хакатон", company, title, url
        elif kind in ("Курс", "Школа"):
            yield "Курс", company, title, url
        elif kind == "Стажировка" and company in COMPANIES and TECH.search(card.get_text(" ", strip=True)):
            yield "Стажировка", company, title, url


def championship_cards(soup):
    cards = soup.select("article.champ-card")
    if not cards and not soup.select_one(".champ-list .champ-empty"):
        raise ValueError("Не найден список соревнований")
    for card in cards:
        if "champ-card--archive" in card["class"] or card.select_one(".champ-card__chip--done"):
            continue
        if HACK.search(card.get_text(" ", strip=True)):
            a = card.select_one(".champ-card__title a")
            company = card.select_one(".champ-card__company").get_text(strip=True)
            url = link(a)
            if url.startswith(SITE + "/") or TECH.search(card.get_text(" ", strip=True)):
                yield "Хакатон", company, a.get_text(strip=True), url


def vacancies(soup):
    cards = soup.select(".new-vacancies-card, .nmp-card--vacancy")
    if not cards:
        raise ValueError("Не найдены карточки вакансий")
    for card in cards:
        title = card.select_one("h3, h4").get_text(strip=True)
        tags = list(card.stripped_strings)
        if "Стажировка" not in tags and not re.search("стаж[её]р", title, re.I):
            continue
        if TECH.search(title):
            a = card if card.name == "a" else card.select_one(".new-vacancies-card__content-link")
            yield link(a), title


def collect(today):
    # Словарь по ссылке убирает повторы до загрузки подробных страниц.
    events = {}
    for path in ["/event/", "/event/filter/it-events/",
                 "/event/filter/type_activity-is-kurs-or-shkola/apply/",
                 "/event/filter/type_activity-is-internship/indystry-is-it/apply/"]:
        for kind, company, title, url in event_cards(download(SITE + path)):
            events[url] = kind, company, title
    for kind, company, title, url in championship_cards(download(SITE + "/championships/")):
        events[url] = kind, company, title

    rows = {}
    for url, (kind, company, title) in events.items():
        # Внешние ссылки показываем по карточке, сторонние сайты не обходим.
        if not url.startswith(SITE + "/"):
            rows[url] = kind, company, title, "—", Dates()
            continue
        page = download(url)
        if not page.h1:
            raise ValueError(f"Не открылась карточка {url}")
        content = page.select_one(".event-content .left-col") or page.select_one(".event-content, main")
        tags = [tag.get_text(strip=True) for tag in page.select(".event-header .content-block-wrap__tag")]
        topic = " ".join([title, *tags, (content or page.h1.parent).get_text(" ", strip=True)])
        if kind in ("Хакатон", "Курс") and not TECH.search(topic):
            continue
        place = "—"
        for field in page.select(".event-sidebar .char"):
            if "Формат" in field.get_text():
                place = field.select_one(".char-description").get_text(strip=True)
        rows[url] = kind, company, title, place, changellenge_dates(page)

    jobs = {}
    for path in ["/", "/vacancy/", "/vacancy/filter/type_vacancy-is-internship/indystry-is-it/apply/"]:
        jobs.update(vacancies(download(SITE + path)))
    for url, title in jobs.items():
        if not url.startswith(SITE + "/"):
            continue
        page = download(url)
        employer = page.select_one('[itemprop=hiringOrganization] [itemprop=name]')
        if not employer:
            raise ValueError(f"Не найдена компания: {url}")
        company = employer["content"].strip()
        city = page.select_one('[itemprop=addressLocality]')
        if company in COMPANIES:
            place = city["content"] if city else "—"
            rows[url] = "Стажировка", company, title, place, changellenge_dates(page)
    rows.update(collect_ods(download, COMPANIES, HACK, TECH, today))
    # В одной публикации Telegram может быть сразу несколько предложений.
    return list(rows.items()) + collect_channels(download, COMPANIES, TECH, today)


def cell(value):
    return " ".join(value.split()).replace("|", r"\|").replace("[", "［").replace("]", "］").replace("<", "&lt;")


def show_date(value):
    return value.strftime("%d.%m.%Y") if value else "—"


def source_name(url):
    if url.startswith(TELEGRAM):
        return "@" + url.removeprefix(TELEGRAM).split("/")[0]
    return "ODS" if url.startswith(ODS + "/") else "Changellenge"


def render(rows, previous, today):
    rows = [(url, row) for url, row in rows
            if (row[4].deadline or date.max) >= today and (row[4].end or date.max) >= today]
    counts = Counter(source_name(url) for url, row in rows)
    channels = [f"[@{name}]({TELEGRAM}s/{name}) — {counts['@' + name]}" for name in CHANNELS]
    lines = ["# Хакатоны, ML-соревнования, IT-стажировки и курсы", "",
             f"Проверено {today:%d.%m.%Y} по Москве · "
             f"[Changellenge]({SITE}/) — {counts['Changellenge']} · [ODS]({ODS}/) — {counts['ODS']}", "",
             "Telegram · " + " · ".join(channels), "",
             "🟢 Новое объявление · 🟡 Регистрация заканчивается сегодня, завтра или послезавтра", ""]
    headings = {"Хакатон": "Хакатоны", "ML-соревнование": "ML-соревнования",
                "Стажировка": "Стажировки", "Курс": "Курсы и школы"}
    for category, heading in headings.items():
        table = []
        for url, (kind, company, title, place, dates) in rows:
            if kind != category:
                continue
            link_text = f"[{cell(title)}]({url})"
            mark = "🟢 " if link_text not in previous else ""
            if dates.deadline and (dates.deadline - today).days < 3:
                mark += "🟡 "
            source = source_name(url)
            name = mark + link_text
            if url.startswith(TELEGRAM):
                source = f"`{source}`"
                if not dates.deadline and kind == "Стажировка":
                    name += " · Набор нужно уточнить"
            if kind == "Курс" and not dates.deadline:
                if dates.start and dates.start <= today:
                    name += " · Курс уже идёт, запись нужно уточнить"
                else:
                    name += " · Запись нужно уточнить"
            row = (f"| {cell(company)} | {name} | {cell(place)} | "
                   f"{show_date(dates.start)} | {show_date(dates.end)} | {show_date(dates.deadline)} | {source} |")
            table.append((dates.deadline or date.max, dates.start or date.max, row))
        lines.append(f"## {heading} ({len(table)})\n")
        if table:
            lines += ["| Компания или хаб | Название | Город или формат | Начало | Окончание | Дедлайн регистрации | Источник |",
                      "|---|---|---|---|---|---|---|"]
            lines += [row for _, _, row in sorted(table)]
        else:
            lines.append("На проверенных страницах подходящих объявлений нет.")
        lines.append("")
    lines.append("Начало и окончание — даты проведения. Прочерк означает, что точных данных нет. "
                 "Условия регистрации проверяй по ссылке.")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    old = REPORT.read_text(encoding="utf-8") if REPORT.exists() else ""
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    report = render(collect(today), old, today)
    REPORT.write_text(report, encoding="utf-8")
    print(report)
