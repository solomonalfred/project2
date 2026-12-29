"""Публичные каталоги Open Data Science."""

import json
import re
from urllib.parse import quote

from bs4 import BeautifulSoup

from dates import moscow_date, text_dates

ODS = "https://ods.ai"
CONTEST = re.compile(r"contest|challenge|\bcup\b|соревнован|конкурс|чемпионат", re.I)
INTERN = re.compile(r"стаж[её]р|стажировк|\bintern(ship)?\b", re.I)


def page_data(soup):
    # Данные карточек уже есть в HTML. Запускать JavaScript не требуется.
    block = soup.select_one("script#__NEXT_DATA__")
    if not block:
        raise ValueError("ODS не вернул данные каталога")
    return json.loads(block.string)["props"]["pageProps"]


def ods_dates(item, details):
    # Статус открытой регистрации сам по себе не сообщает срок.
    fields = item.get("dates") or {}
    start = item.get("start_dt") or fields.get("start_date")
    end = item.get("end_dt") or fields.get("final_date")
    registration = details.get("registration") or {}
    blocks = [block.get("content") for block in (details.get("content") or []) if isinstance(block, dict)]
    texts = [item.get("description"), registration.get("description"), *blocks]
    text = " ".join(s for s in texts if isinstance(s, str))
    dates = text_dates(BeautifulSoup(text, "html.parser").get_text(" ", strip=True))
    dates.start = moscow_date(start) or dates.start
    dates.end = moscow_date(end) or dates.end
    return dates


def ods_courses(download, tech, today):
    rows = {}
    groups = page_data(download(ODS + "/tracks"))["courses"]["groups"]
    for group in groups:
        # В каталоге треков есть ещё секции конференций и встречи.
        if not group["title"].startswith("ODS Course Season"):
            continue
        for course in group["courses"]:
            if course["is_private"] or not course["is_published"] or not course["is_available"]:
                continue
            title = course["title"]
            if not tech.search(title + " " + (course.get("description") or "")):
                continue
            # У архивных потоков тоже бывает кнопка Join.
            last_date = moscow_date(course.get("end_dt") or course.get("start_dt"))
            if last_date and last_date < today:
                continue
            if not last_date and not course.get("is_announced"):
                continue
            url = ODS + "/tracks/" + quote(course["slug"], safe="")
            details = page_data(download(url))["track"]
            form = details.get("registration")
            if not form or form.get("is_limit_exceed") or form.get("is_completed"):
                continue
            hubs = course.get("related_hubs") or []
            hub = hubs[0]["title"] if hubs else "ODS"
            rows[url] = "Курс", hub, title, "—", ods_dates(course, details)
    return rows


def collect_ods(download, companies, hack, tech, today):
    rows = {}
    for section in ["competitions", "tasks", "events"]:
        data = page_data(download(f"{ODS}/{section}"))
        key = "events" if section == "events" else "competitions"
        items = data["activePageData"][key]
        print(f"ODS /{section} — активных карточек: {len(items)}")
        for item in items:
            title = item["title"]
            text = title + " " + (item.get("description") or "")
            is_hack = hack.search(title) or item.get("subtype") == "hackathon"
            if section == "events":
                if not is_hack or item["status"] in ("past", "cancelled") or not item.get("is_public", True):
                    continue
            else:
                status = item["status"]
                if item.get("is_private") or status["is_finished"] or not status["is_registration_available"]:
                    continue
                # В /tasks есть и домашние задания, и сбор заявок на выступления.
                if section == "tasks" and not is_hack and not (tech.search(text) and CONTEST.search(title)):
                    continue
            hubs = item.get("related_hubs") or []
            company = hubs[0]["title"] if hubs else "—"
            kind = "Хакатон" if is_hack else "ML-соревнование"
            url = f"{ODS}/{section}/" + quote(item["slug"], safe="")
            key = "event" if section == "events" else "competition"
            details = page_data(download(url)).get(key, {})
            rows[url] = kind, company, title, "—", ods_dates(item, details)

    jobs = page_data(download(ODS + "/jobs"))["vacancies"]["vacancies"]
    print(f"ODS /jobs — вакансий: {len(jobs)}")
    for job in jobs:
        title = job["title"]
        if job["status"] != "Published" or not tech.search(title):
            continue
        if job.get("type_of_employment") != "Internship" and not INTERN.search(title):
            continue
        url = ODS + "/jobs/" + quote(job["id"], safe="")
        details = page_data(download(url))["vacancy"]
        if details["status"] != "Published":
            continue
        # В списке указан автор объявления. Работодатель есть в самой вакансии.
        group = details.get("group") or {}
        group_name = group.get("title") or ""
        employer = details.get("company_name") or group_name
        names = {employer.strip().casefold(), group_name.strip().casefold()}
        if not any(company.casefold() in names for company in companies):
            continue
        place = ", ".join(details.get("cities") or []) or details.get("work_type") or "—"
        description = (details.get("description") or "") + " " + (details.get("working_conditions") or "")
        dates = text_dates(BeautifulSoup(description, "html.parser").get_text(" ", strip=True))
        rows[url] = "Стажировка", employer, title, place, dates
    rows.update(ods_courses(download, tech, today))
    return rows
