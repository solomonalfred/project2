"""Даты проведения и последний день подачи заявки."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
DAY_MONTH = r"\d{1,2} (?:" + "|".join(MONTHS) + ")"
DATE = r"\d{1,2}\.\d{1,2}\.20\d{2}|" + DAY_MONTH + r" 20\d{2}"


@dataclass
class Dates:
    start: date | None = None
    end: date | None = None
    deadline: date | None = None


def moscow_date(timestamp):
    if not timestamp:
        return None
    value = datetime.fromisoformat(timestamp)
    if value.tzinfo:
        value = value.astimezone(ZoneInfo("Europe/Moscow"))
    return value.date()


def russian_date(text):
    if "." in text:
        return datetime.strptime(text, "%d.%m.%Y").date()
    day, month, year = text.lower().split()
    return date(int(year), MONTHS.index(month) + 1, int(day))


def labeled_date(text, label):
    pattern = rf"\b(?:{label})\s*[:—–-]?\s*({DATE})\b"
    values = {russian_date(s) for s in re.findall(pattern, text, re.I)}
    # При разных сроках для отдельных направлений общей даты нет.
    return values.pop() if len(values) == 1 else None


def text_dates(text):
    text = " ".join(text.split())
    subject = r"(?: (?:программы|курса|обучения|стажировки|хакатона|соревнования))?"
    start = labeled_date(text, rf"(?:старт|начало|дата начала){subject}")
    end = labeled_date(text, rf"(?:завершение|окончание|дата окончания|финал){subject}")
    deadline = labeled_date(text, r"дедлайн регистрации|дата окончания регистрации|регистрация (?:открыта )?до|"
                                  r"при[её]м заявок (?:открыт )?до|заявки принимаются до|подать заявку можно до|"
                                  r"подать заявку до|подай(?:те)? заявку до|регистрируй(?:ся|тесь) до|"
                                  r"дедлайн|регистрация команды до|набор до|заявки до|"
                                  r"запись (?:на курс )?(?:открыта )?до|дедлайн подачи заявок|registration deadline")
    period = re.search(rf"(?:стажировка|хакатон|соревнование|курс|обучение|даты проведения|сроки проведения)"
                       rf"(?: пройд[её]т)?\s*:?\s*с ({DATE}) (?:по|до) ({DATE})", text, re.I)
    if period:
        start, end = map(russian_date, period.groups())
    return Dates(start, end, deadline)


def post_dates(text, published):
    # В декабрьском посте «5 января» относится уже к следующему году.
    def add_year(match):
        month = MONTHS.index(match[0].lower().split()[1]) + 1
        year = published.year + 1 if published.month - month > 6 else published.year
        return f"{match[0]} {year}"

    text = re.sub(rf"\b{DAY_MONTH}\b(?!\s+20\d{{2}})", add_year, text, flags=re.I)
    text = re.sub(rf"до ({DATE}) ид[её]т набор", r"набор до \1", text, flags=re.I)
    dates = text_dates(text)
    # Варианты «12–13 марта» и «29 января – 1 февраля 2027».
    for match in re.finditer(rf"\b({DATE}|\d{{1,2}})\s*(?:[-–—]|по|до)\s*({DATE})\b", text, re.I):
        first, last = match.groups()
        end = russian_date(last)
        prefix = re.split(r"[\n,;.!?]", text[:match.start()])[-1]
        if re.search(r"регистрац|при[её]м заявок|запись", prefix, re.I):
            dates.deadline = end
            continue
        start = end.replace(day=int(first)) if first.isdigit() else russian_date(first)
        if start <= end and not dates.end:
            dates.start, dates.end = start, end
    return dates


def changellenge_dates(soup):
    # В JSON-LD startDate иногда повторяет дату закрытия регистрации.
    content = soup.select_one(".event-content, [itemprop=description], main") or soup
    dates = text_dates(content.get_text(" ", strip=True))
    for field in soup.select(".event-sidebar .char"):
        label = field.select_one(".char-title")
        value = field.select_one(".char-description")
        if not value:
            continue
        name = (label or field).get_text(" ", strip=True).lower()
        match = re.fullmatch(DATE, " ".join(value.text.split()), re.I)
        if not match:
            continue
        if "дата окончания регистрации" in name:
            dates.deadline = russian_date(match[0])
        elif name in ("дата начала", "дата начала мероприятия", "дата начала стажировки", "дата начала курса"):
            dates.start = russian_date(match[0])
        elif name in ("дата окончания", "дата окончания мероприятия", "дата окончания стажировки", "дата окончания курса"):
            dates.end = russian_date(match[0])

    # На лендингах чемпионатов дата стоит перед названием этапа.
    timeline = [" ".join(node.text.split()) for node in soup.select(".tn-atom")]
    for value, label in zip(timeline, timeline[1:]):
        match = re.fullmatch(rf"({DATE})(?: \d{{1,2}}:\d{{2}})?", value, re.I)
        if not match:
            continue
        if label.lower() == "дедлайн регистрации":
            dates.deadline = russian_date(match[1])
        elif label.lower() in ("старт", "старт первого тура", "начало хакатона"):
            dates.start = russian_date(match[1])
        elif label.lower() in ("финал", "завершение", "окончание хакатона"):
            dates.end = russian_date(match[1])
    return dates
