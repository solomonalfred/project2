"""Public Changellenge and ODS catalogs from the original course project."""
import json
import logging
import re
from datetime import datetime
from time import monotonic
from urllib.parse import quote, urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import requests

from feeds import Post
from legacy.project2.dates import changellenge_dates, moscow_date
from rules import classify

CH = "https://changellenge.com"
ODS = "https://ods.ai"
CH_LISTS = (
    "/championships/", "/event/", "/event/filter/it-events/",
    "/event/filter/type_activity-is-kurs-or-shkola/apply/",
    "/event/filter/type_activity-is-internship/indystry-is-it/apply/",
    "/vacancy/filter/type_vacancy-is-internship/indystry-is-it/apply/", "/vacancy/", "/",
)
ODS_LISTS = ("competitions", "tasks", "events", "jobs", "tracks")
HACK = re.compile(r"\bhack\b|хакатон|hackathon", re.I)
INTERN = re.compile(r"стажир|стаж[её]р|\bintern(ship)?\b", re.I)


def _text(node):
    return " ".join(node.stripped_strings) if node else ""


def _load(url):
    # Only follow single same-origin redirects. External registration links
    # are shown in the feed but never requested.
    with requests.get(url, timeout=(4, 8), allow_redirects=False) as response:
        if response.is_redirect:
            target = urljoin(url, response.headers["Location"])
            if urlsplit(target)[:2] != urlsplit(url)[:2]:
                raise ValueError("External redirect")
            with requests.get(target, timeout=(4, 8), allow_redirects=False) as redirected:
                redirected.raise_for_status()
                return BeautifulSoup(redirected.content, "html.parser")
        response.raise_for_status()
        return BeautifulSoup(response.content, "html.parser")


def _ch_entries(page):
    for card in page.select("article.event-card, article.champ-card, .new-vacancies-card, .nmp-card--vacancy"):
        if "champ-card--archive" in card["class"] or card.select_one(".champ-card__chip--done"):
            continue
        if "event-card" in card["class"]:
            name = _text(card.select_one(".event-card__title"))
            company, _, kind = _text(card.select_one(".event-card__subtitle")).partition("•")
            link = card.select_one(".event-card__link")
            if kind.strip() == "Школа":
                kind = "Курс"
        elif "champ-card" in card["class"]:
            link = card.select_one(".champ-card__title a")
            name = _text(link)
            company = _text(card.select_one(".champ-card__company"))
            kind = "Хакатон" if HACK.search(_text(card)) else "Кейс-чемпионат"
        else:
            name = _text(card.select_one("h3, h4"))
            if not INTERN.search(_text(card)):
                continue
            company, kind = "", "Стажировка"
            link = card if card.name == "a" else card.select_one(".new-vacancies-card__content-link")
        if not name or not link or not link.get("href"):
            continue
        url = urlsplit(urljoin(CH, link["href"]))
        if url.scheme != "https" or not url.hostname or url.username:
            continue
        address = CH + url.path if url.netloc == "changellenge.com" else url.geturl()
        yield address, (name, kind.strip(), company.strip(), _text(card))


def _ch_post(url, data, load):
    name, kind, company, card = data
    page = load(url) if url.startswith(CH + "/") else None
    if kind in ("Кейс-чемпионат", "Хакатон") and kind.lower() not in name.lower():
        name, kind = f"{kind} · {name}", ""
    lines = [name, kind, company]
    if page:
        dates = changellenge_dates(page)
        if dates.deadline:
            lines.append(f"Приём заявок до {dates.deadline}")
        if dates.start:
            lines.append(f"Дата проведения {dates.start}")
        if dates.end:
            lines.append(f"Окончание мероприятия {dates.end}")
        for item in page.select(".event-sidebar .char"):
            label = _text(item.select_one(".char-title"))
            value = _text(item.select_one(".char-description"))
            if "начал" in label.lower() and "регистрац" in label.lower():
                lines.append(f"Начало регистрации {value}")
            elif "формат" in label.lower():
                lines.append(value)
        employer = page.select_one("[itemprop=hiringOrganization] [itemprop=name]")
        if employer:
            lines.append(employer.get("content") or _text(employer))
        body = page.select_one(".event-content .left-col, .event-content, [itemprop=description]") or page.find("main")
        lines.append(_text(body)[:6000] or card)
    else:
        lines.append(card)
    return Post(url, "\n".join(filter(None, lines)))


def _props(page):
    if not page:
        return {}
    tag = page.select_one("script#__NEXT_DATA__")
    if not tag:
        raise ValueError("No ODS catalog")
    return json.loads(tag.string)["props"]["pageProps"]


def _ods_entries(section, data, today):
    if section == "tracks":
        items = [item for group in data["courses"]["groups"]
                 if group["title"].startswith("ODS Course Season") for item in group["courses"]]
    elif section == "jobs":
        items = data["vacancies"]["vacancies"]
    else:
        items = data["activePageData"]["events" if section == "events" else "competitions"]
    for item in items:
        slug = item.get("id" if section == "jobs" else "slug")
        status = item.get("status")
        if not slug or item.get("is_private") or not item.get("is_public", True):
            continue
        title = item["title"]
        hack = HACK.search(title) or item.get("subtype") == "hackathon"
        if section == "tracks":
            last = moscow_date(item.get("end_dt") or item.get("start_dt"))
            if not (item.get("is_published") and item.get("is_available")):
                continue
            if (last and last < today) or (not last and not item.get("is_announced")):
                continue
            kind, key = "Курс", "track"
        elif section == "jobs":
            if status != "Published" or not (item.get("type_of_employment") == "Internship" or INTERN.search(title)):
                continue
            kind, key = "Стажировка", "vacancy"
        elif section == "events":
            if status in ("past", "cancelled"):
                continue
            kind, key = classify(title, today)["kind"] or "Митап", "event"
        else:
            if not isinstance(status, dict) or status.get("is_finished") or not status.get("is_registration_available"):
                continue
            if section == "tasks" and not hack and not re.search(r"contest|challenge|\bcup\b|соревнован|конкурс|чемпионат", title, re.I):
                continue
            kind, key = "Соревнование по ML", "competition"
        url = f"{ODS}/{section}/" + quote(str(slug), safe="")
        yield url, (item, "Хакатон" if hack else kind, key)


def _ods_post(url, data, load):
    item, kind, key = data
    page = load(url)
    details = _props(page).get(key) or {}
    form = details.get("registration") or {}
    if form.get("is_limit_exceed") or form.get("is_completed"):
        return None
    if key == "track" and page and not form:
        return None
    if key == "vacancy" and details.get("status", "Published") != "Published":
        return None
    hub = (item.get("related_hubs") or [{}])[0]
    company = details.get("company_name") or (details.get("group") or {}).get("title") or hub.get("title") or "ODS"
    lines = [item["title"], kind, company]
    dates = item.get("dates") or {}
    for label, field in (("Дата проведения", item.get("start_dt") or dates.get("start_date")),
                         ("Окончание мероприятия", item.get("end_dt") or dates.get("final_date")),
                         ("Начало регистрации", form.get("start_dt") or dates.get("registration_start_date")),
                         ("Регистрация до", form.get("end_dt") or dates.get("registration_end_date"))):
        if field:
            lines.append(f"{label} {moscow_date(field)}")
    fields = [form.get("description"), item.get("description"), details.get("description"), details.get("working_conditions")]
    fields += [b.get("content") for b in details.get("content") or [] if isinstance(b, dict)]
    lines.extend(_text(BeautifulSoup(s, "html.parser")) for s in fields if isinstance(s, str))
    return Post(url, "\n".join(dict.fromkeys(lines))[:9000])


def catalog_posts(source):
    until = monotonic() + 100
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    ods = source["page"] == "ods"
    entries = {}
    posts = []
    errors = (requests.RequestException, ValueError, KeyError, TypeError, AttributeError)

    def load(url):
        if monotonic() >= until:
            return None
        try:
            return _load(url)
        except errors as error:
            logging.warning("Catalog %s: %s", urlsplit(url).path, type(error).__name__)
            return None

    # Process all indexes first so a slow detail page never hides the other sections.
    for section in ODS_LISTS if ods else CH_LISTS:
        page = load(f"{ODS}/{section}" if ods else CH + section)
        if not page:
            continue
        try:
            entries.update(_ods_entries(section, _props(page), today) if ods else _ch_entries(page))
        except errors as error:
            logging.warning("Catalog %s: %s", section, type(error).__name__)
    for url, data in entries.items():
        try:
            post = (_ods_post if ods else _ch_post)(url, data, load)
            if post:
                posts.append(post)
        except errors as error:
            logging.warning("Card %s: %s", urlsplit(url).path, type(error).__name__)
    return posts
