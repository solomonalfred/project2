"""Локальный разбор анонсов без сети. Словари применяются к тексту в нижнем регистре."""

import re
import unicodedata
from datetime import date

# Первое совпадение задаёт тип. Узкие категории идут перед общими.
KINDS = {
    "Хакатон": r"х[ае]к[ао]тон\w*|дататон\w*|дата[ -]тон\w*|hack(?:athons?)?|datathons?|хакфест\w*",
    "Кейс-чемпионат": r"кейс[ -]?(?:чемпионат|турнир|баттл|марафон|конкурс)\w*|case[ -](?:competition|championship|challenge|cup)s?",
    "Грант": r"грант(?:а|у|ом|е|ы|ов|ам|ами|ах|ов\w+)?|стипенди\w*|scholarships?|fellowships?|grants?",
    "Стажировка": r"стажир\w*|стажер\w*|интернатур\w*|internships?|interns?|traineeships?|летн\w* практик\w*",
    "Олимпиада": r"олимпиад\w*|olympiads?",
    "Соревнование": r"соревновани\w*|турнир\w*|чемпионат\w*|контест\w*|челлендж\w*|competitions?|contests?|challenges?|ctf|icpc|cups?|кубок|кубка",
    "Конкурс": r"конкурс(?:а|у|ом|е|ы|ов|ам|ами|ах)?|open call",
    "Научная школа": r"(?:летн|зимн|весенн|осенн|выездн|сезонн|научн)\w* школ\w*|(?:summer|winter) schools?",
    "Поступление": r"поступлени\w*|вступительн\w* (?:испытани|экзамен)\w*|приемн\w* кампани\w*|admissions?|д(?:ень|ни) открытых дверей",
    "Мини-курс": r"мини[ -]?курс\w*|mini[ -]?courses?|интенсив\w*|буткемп\w*|boot[ -]?camps?",
    "Лекция": r"лекци\w*|лектори\w*|lectures?|public talks?|открыт\w* (?:заняти|урок)\w*",
    "Семинар": r"семинар\w*|вебинар\w*|(?:web|sem)inars?|коллоквиум\w*",
    "Мастер-класс": r"мастер[ -]?класс\w*|воркшоп\w*|workshops?|master[ -]?class(?:es)?",
    "Курс": r"курс(?:а|у|ом|е|ы|ов|ам|ами|ах)?|courses?|программ\w* (?:обучения|переподготовки)|школ\w* (?:анализа данных|21)|школа(?= (?:по|для|программирования|разработки|ml|ai|ds|devops|данных)\b)",
    "Конференция": r"конференци\w*|форум\w*|симпозиум\w*|conferences?|summits?",
    "Митап": r"митап\w*|meet[ -]?ups?|встреч[аиу] сообщества|д(?:ень|ни) карьер\w*|ярмарк\w* вакансий|networking",
    "Акселератор": r"акселератор\w*|инкубатор\w*|accelerators?|демо[ -]?день|demo day",
}

TOPICS = {
    "ИИ и ML": r"ии|ai|мл|ml|artificial intelligence|искусственн\w* интеллект\w*|машинн\w* обучени\w*|machine learning|шад|фии|airi|kaggle|catboost|xgboost|scikit[ -]learn|обучени\w* с подкреплением|reinforcement learning",
    "Глубокое обучение": r"dl|дл|deep learning|глубок\w* обучени\w*|нейро(?:нн\w* сет\w*|сет\w*|нк\w*)|neural net\w*|pytorch|tensorflow|keras|диффузионн\w* модел\w*|gan|cnn|трансформер\w*",
    "Компьютерное зрение": r"cv|computer vision|(?:компьютерн|машинн|техническ)\w* зрени\w*|opencv|обработк\w* (?:изображени|видео)\w*|3d vision|детекци\w* объект\w*|сегментаци\w* изображени\w*",
    "NLP и LLM": r"nlp|llms?|больш\w* языков\w* модел\w*|языков\w* модел\w*|обработк\w* естественн\w* язык\w*|natural language processing|rag|генеративн\w* (?:ии|модел\w*)|genai|gpt|gigachat|гигачат|распознавани\w* речи|speech recognition",
    "Аналитика и Data Science": r"аналитик\w*|аналитич\w*|analytics|анализ\w* данных|data (?:science|analysis|analysts?|scientists?)|дата[ -]?сайен\w*|ds|bi|power[ -]?bi|a/b[ -]?тест\w*|визуализаци\w* данных|tableau|pandas|numpy|дата[ -]?анал\w*|рекомендательн\w* систем\w*",
    "Инженерия данных": r"data engineer\w*|инженер\w* данных|big data|больш\w* данн\w*|баз\w* данных|хранилищ\w* данных|субд|sql|postgres(?:ql)?|clickhouse|spark|hadoop|kafka|airflow|etl|dwh|dbt",
    "Программирование": r"программирован\w*|разработ(?:к\w*|чик\w*)|программист\w*|кодинг\w*|coding|programming|developer\w*|software engineer\w*|алгоритм\w*|структур\w* данных|python|питон\w*|c\+\+|c#|java|kotlin|javascript|typescript|go(?:lang)?|rust|swift|scala|php|ruby|dart|cuda|git|open[ -]?source|олимпиадн\w* программировани\w*",
    "Веб и мобильная разработка": r"(?:back|front)[ -]?end|full[ -]?stack|(?:б[эе]к|фронт)[ -]?[эе]нд\w*|фулст[еэ]к\w*|web[ -]?dev\w*|веб[ -]?разработ\w*|android|ios|react|vue|django|fastapi|flutter|node\.js",
    "DevOps и MLOps": r"dev[ -]?ops|девопс\w*|ml[ -]?ops|llmops|sre|инфраструктур\w*|облачн\w* (?:сервис|технологи|вычислени)\w*|cloud|linux|docker|kubernetes|k8s|ci[ /-]?cd|terraform|ansible|prometheus|grafana|администрирован\w*|микросервис\w*|распределенн\w* систем\w*|highload",
    "Математика": r"математик\w*|математическ\w*|статистик\w*|statistics|теори\w* вероятност\w*|линейн\w* алгебр\w*|численн\w* метод\w*|метод\w* оптимизаци\w*|тензор\w*",
    "Информационная безопасность": r"кибербезопасност\w*|информационн\w* безопасност\w*|infosec|cyber[ -]?security|ctf|devsecops",
    "Робототехника": r"робототехник\w*|robotics|беспилотн\w*|автономн\w* систем\w*|iot|интернет вещей|embedded",
    "Тестирование": r"a?qa|тестировани\w*|автоматизаци\w*|автотест\w*|тестировщик\w*|quality assurance",
    "ИТ": r"ит|it|информационн\w* технологи\w*|информатик\w*|айти\w*|финтех\w*|fintech|computer science",
}

PEOPLE = {
    "Дмитрий Ватолин": r"(?:ватолин|vatolin)(?:а|у|ым|е)?",
    "Антон Конушин": r"(?:конушин|konushin)(?:а|у|ым|е)?",
    "Иван Оселедец": r"оселед(?:ец(?:а|у|ем|е)?|ц(?:а|у|ом|ем|е))|oseledets|oseledetz",
}


def _matches(dictionary, text):
    return [label for label, pattern in dictionary.items()
            if re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text)]


_MONTHS = ("январ", "феврал", "март", "апрел", "ма", "июн",
           "июл", "август", "сентябр", "октябр", "ноябр", "декабр")
_MONTH = (r"янв(?:ар[ья])?|фев(?:рал[ья])?|мар(?:та?)?|апр(?:ел[ья])?|ма[йя]|"
          r"июн[ья]?|июл[ья]?|авг(?:уста?)?|сен(?:т(?:ябр[ья])?)?|окт(?:ябр[ья])?|"
          r"ноя(?:бр[ья])?|дек(?:абр[ья])?")
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_DATE = (rf"20\d\d-\d\d-\d\d|{_DAY}\.\d{{1,2}}(?:\.(?:20)?\d\d)?|"
         rf"{_DAY}\s+(?:{_MONTH})(?:\.?\s+20\d\d)?")
# Слева разрешён день без месяца только в паре («5–10 апреля»).
_SPAN = re.compile(rf"(?<![\w.])(?:(?P<left>{_DATE}|{_DAY})\s*(?:-|по|до)\s*)?"
                   rf"(?P<right>{_DATE})(?!\w|\.\d)")


def _parts(value):
    """День, месяц, год. Недостающие компоненты диапазона объединяются позже."""
    if "-" in value:
        year, month, day = map(int, value.split("-"))
        return day, month, year
    numbers = list(map(int, re.findall(r"\d+", value)))
    word = re.search("[а-я]+", value)
    if word:
        numbers.insert(1, next(i for i, name in enumerate(_MONTHS, 1)
                               if word[0].startswith(name[:3])))
    if len(numbers) == 3 and numbers[2] < 100:
        numbers[2] += 2000
    return (numbers + [None, None])[:3]


def _dates(span, today):
    d2, m2, y2 = _parts(span["right"])
    d1, m1, y1 = _parts(span["left"] or span["right"])
    m1 = m1 or m2
    crosses_year = int(m1 - m2 > 6)
    if not y1 and not y2 and today is None:
        raise ValueError("Missing year")
    if not y1:
        y1 = y2 - crosses_year if y2 else today.year + int(today.month - m1 > 6)
    start = date(y1, m1, d1)
    end = date(y2 or y1 + crosses_year, m2, d2)
    if end < start:
        raise ValueError("Reversed date range")
    return start.isoformat(), end.isoformat()


_REG = r"регистрац\w*|(?:за)?регистрир\w*|заяв(?:к\w*|ок)|анкет\w*|запис(?:ь|аться|и)|набор\w*|набираем|отклик\w*|registration|applications?"
_END = r"дедлайн\w*|deadline|крайн\w* (?:срок|дат\w*)|срок подачи|окончани\w*|заверш\w*|закр(?:ыт|оет|ыва)\w*|истека\w*|продл(?:ен\w*|или)|заканчи\w*|конец|closes?"
_BEGIN = r"старт(?:ует|уют|овал\w*|а)?|нач(?:ал\w*|н\w*|ина\w*)|откр(?:оет\w*|ытие|ыва\w*)|opens?"
_WHEN = r"пройдет|проходит|обучение|состоится|состоятся|пройдут|когда|проведение|дат[аы] проведения|сроки проведения|мероприятие|ждем вас|встречаемся|выступит|проведет|starts?"


def _has(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text)


def _role(before, after, ranged):
    """Распознаём роль даты по соседним словам, не по порядку дат в тексте."""
    before = re.split(r"[.!?;\n]", before[-100:].rstrip())[-1].strip()
    after = re.split(r"[.!?;,\n]", after[:65])[0].strip(" :-")
    after = re.sub(r"^(?:в\s+)?\d{1,2}:\d\d\s*(?:мск)?\s*", "", after).strip(" :-")
    until = re.search(r"\b(?:до|по|не позднее|until|by)(?:\s+\d\d?:\d\d(?:\s+мск)?)?$", before)
    # «15 мая откроется регистрация», «3 мая пройдёт лекция».
    if re.match(rf"(?:{_BEGIN}|{_END}|{_WHEN}|финал)\b", after) or (
            (until or ranged) and _has(_REG, after)):
        context = after
    else:
        context = before.rsplit(",", 1)[-1]
        if not _has(f"{_REG}|{_END}|{_BEGIN}|{_WHEN}", context):
            context = before
    if _has(r"сдачи|отправки решений|подведения итогов|объявления результатов|публикация|опубликовано", context):
        return None
    if _has(_REG, context):
        if ranged:
            return "registration_start"
        if until or _has(_END, context):
            return "registration_end"
        if _has(_BEGIN, context) or re.search(r"\b(?:с|from)\s*$", before):
            return "registration_start"
    elif _has(r"дедлайн\w*|deadline|срок подачи", context):
        return "registration_end"
    elif _has(r"финал|окончани\w*|завершени\w*|закончится|завершится|конец", context):
        return "event_end"
    elif not until and not _has(_END, context) and (
            _has(_WHEN, context) or _has(_BEGIN, context)
            or _matches(KINDS, before.rsplit(",", 1)[-1])):
        return "event_start"
    return None


def _normalize(text):
    text = unicodedata.normalize("NFKC", text).lower().replace("ё", "е")
    return re.sub("[–—−‑‐]", "-", text)


def ongoing_round(text, published):
    """A later round of a game explicitly in progress is not the start of the game."""
    text = _normalize(text)
    extension = re.search(rf"\b(?:игра|хакатон|турнир|соревнование|челлендж|конкурс) "
                          rf"(?:продолжается|продлен[ао]?|продлевается) до ({_DATE})\b", text)
    if not extension:
        return None
    stage = re.search(rf"\b({_DATE})\s+(?:стартует|начнется|начинается) "
                      r"(?:второй|третий|следующий|новый) (?:сезон|этап|раунд)\b", text)
    if not stage:
        return None
    finish = mentioned_dates(extension[1], published)
    start = mentioned_dates(stage[1], published)
    if len(start) == len(finish) == 1:
        start, finish = start.pop(), finish.pop()
        if published.isoformat() < start <= finish:
            return start, finish
    return None


def mentioned_dates(text: str, today: date | None) -> set[str]:
    """Даты в тексте, включая обе границы каждого корректного диапазона."""
    dates = set()
    for span in _SPAN.finditer(_normalize(text)):
        try:
            dates.update(_dates(span, today))
        except ValueError:
            continue
    return dates


def classify(text: str, today: date | None) -> dict:
    """today — опорная дата. Без неё принимаем лишь даты и диапазоны с годом."""
    text = _normalize(text)
    # Подписи каналов и теги в конце поста часто перечисляют другие типы событий.
    headline = text.strip().partition("\n")[0]
    kinds = _matches(KINDS, headline) or _matches(KINDS, text)
    result = dict(kind=kinds[0] if kinds else "", topics=_matches(TOPICS, text),
                  people=_matches(PEOPLE, text), registration_start=None,
                  registration_end=None, event_start=None, event_end=None)
    values = {key: set() for key in ("registration_start", "registration_end", "event_start", "event_end")}
    spans = list(_SPAN.finditer(text))
    previous = 0
    for i, span in enumerate(spans):
        following = spans[i + 1].start() if i + 1 < len(spans) else len(text)
        before = text[previous:span.start()]
        role = _role(before, text[span.end():following], span["left"])
        if values["registration_start"] and re.fullmatch(
                r"[\s,;.:-]*(?:а\s+)?(?:закроется|окончание|завершится|конец|до|по)[\s:-]*", before):
            role = "registration_end"
        # Отдельная строка с диапазоном, как в «Хакатон по ML\nОнлайн. 29 января – 1 февраля».
        if not role and kinds and span["left"] and re.search(r"(?:^|[.!?\n])[\s•:-]*$", before):
            role = "event_start"
        previous = span.end()
        if not role:
            continue
        try:
            start, end = _dates(span, today)
        except ValueError:
            continue
        values[role].add(end if role.endswith("_end") else start)
        if span["left"] and role.endswith("_start"):
            values[role.replace("_start", "_end")].add(end)
    # У разных программ в одном анонсе могут быть разные сроки.
    for field, dates in values.items():
        if len(dates) == 1:
            result[field] = dates.pop()
    for prefix in ("registration", "event"):
        start, end = prefix + "_start", prefix + "_end"
        if result[start] and result[end] and result[start] > result[end]:
            result[start] = result[end] = None
    return result
