"""Check source identity, card evidence and the release without a topic allowlist."""
import re
from datetime import date, datetime
from urllib.parse import urlsplit


def valid_url(url):
    try:
        parts = urlsplit(url)
        return bool(parts.scheme == "https" and parts.hostname and not parts.username
                    and not parts.password and parts.port in (None, 443)
                    and not re.search(r"[\x00-\x20\\]", url))
    except (ValueError, TypeError):
        return False


def check_post(source, post):
    original = post.original_url or post.url
    if not valid_url(original) or not valid_url(post.url):
        raise ValueError("Invalid source URL")
    source_url, dest = urlsplit(source["url"]), urlsplit(original)
    if source_url.hostname == "t.me":
        expected = re.escape(source_url.path.rstrip("/")) + r"/[1-9]\d*"
        if dest.hostname != "t.me" or not re.fullmatch(expected, dest.path, re.I):
            raise ValueError("Unexpected Telegram channel")
    elif source_url.hostname == "vk.ru":
        group = str(source.get("group_id", ""))
        if dest.hostname != "vk.ru" or not re.fullmatch(rf"/wall-{group}_[1-9]\d*", dest.path):
            raise ValueError("Unexpected VK owner")
    elif source.get("page") != "changellenge" and dest.hostname != source_url.hostname:
        raise ValueError("Unexpected web origin")
    if post.published_at:
        stamp = datetime.fromisoformat(post.published_at.replace("Z", "+00:00"))
        if not stamp.tzinfo:
            raise ValueError("Ambiguous timezone")
    if not post.text.strip() and not (post.kind == "Медиа" and post.published_at):
        raise ValueError("Empty post")


def _terms(text):
    return {word[:5] for word in re.findall(r"[а-яёa-z0-9]{3,}", text.casefold().replace("ё", "е"))}


# A model must not introduce new obligations or contact details in a public card.
CLAIMS = (r"резюме|\bcv\b", r"портфолио", r"мотивационн", r"паспорт", r"тестов\w* задан",
          r"взнос|оплат|плат[её]ж", r"бесплат", r"сертификат", r"собеседован", r"гарантир",
          r"обязательн", r"диплом", r"онлайн|online", r"офлайн|оффлайн|offline")


def check_copy(item, text):
    evidence = item.get("evidence")
    if not isinstance(evidence, dict):
        raise ValueError("Missing evidence")
    normalized = " ".join(text.split())
    for name in ("title", "summary", "action"):
        value, quote = item.get(name), evidence.get(name)
        if not isinstance(value, str) or not isinstance(quote, str):
            raise ValueError("Missing copy or quote")
        quote = " ".join(quote.split())
        if not quote or len(quote) > 500 or quote not in normalized:
            raise ValueError("Missing verbatim quote")
        if name != "action" and _terms(quote) and not _terms(value).intersection(_terms(quote)):
            raise ValueError("Unrelated title or summary")
        if not set(re.findall(r"\d+", value)) <= set(re.findall(r"\d+", normalized)):
            raise ValueError("Unconfirmed number")
        if re.search(r"@\w+|\b[\w.-]+\.(?:ru|com|net|org|io|me)\b", value, re.I):
            raise ValueError("External contact")
        for claim in CLAIMS:
            if re.search(claim, value, re.I) and not re.search(claim, normalized, re.I):
                raise ValueError("Unconfirmed claim")
        if name == "action" and re.search(r"зарегистриру|подайте|запишитесь|отправьте|заполните", value, re.I):
            if (not re.search(r"регист|подат|подай|заяв|запис|отправ|анкет|заполн|apply|register", quote, re.I)
                    or re.search(r"(?:регистрация|при[её]м заявок|набор) (?:закрыт|заверш)", text, re.I)):
                raise ValueError("Application step not supported")


def check_release(data):
    """Stop publication if a rendered card lost its original or its essential fields."""
    for card in data["events"]:
        if not all(isinstance(card.get(k), str) and card[k].strip()
                   for k in ("kind", "title", "action", "source", "url")):
            raise ValueError("Incomplete card")
        if not all(valid_url(link["url"]) for link in [card, *card.get("other_sources", [])]):
            raise ValueError("Unsafe link")
        for prefix in ("registration", "event"):
            start, end = (card.get(f"{prefix}_{k}") for k in ("start", "end"))
            for day in (start, end):
                if day:
                    date.fromisoformat(day)
            if start and end and end < start:
                raise ValueError("Reversed dates")
        if "topics" in card:
            raise ValueError("Topic labels must not enter the feed")
