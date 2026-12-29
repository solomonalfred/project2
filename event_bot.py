"""Event Бот. One idempotent collection cycle and a static Pages build."""
import argparse
import hashlib
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from itertools import zip_longest
from pathlib import Path
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo

from agents import Editor, REVIEW_VERSION, reconcile_original, scout
from copywriting import fallback_action
from feeds import Unavailable, fetch
from rules import ongoing_round
from validation import check_post, check_release

ROOT = Path(__file__).resolve().parent
MOSCOW = ZoneInfo("Europe/Moscow")
STATE = ROOT / ".state" / "events.json"
OUTPUT = ROOT / "dist"


def read_source(source):
    try:
        return fetch(source), "ok"
    except Unavailable as error:
        return [], str(error)
    except HTTPError as error:
        return [], f"HTTP {error.code}"
    except (TimeoutError, URLError, OSError):
        return [], "Источник недоступен"
    except Exception as error:
        print(f"{source['name']}: {type(error).__name__}", file=sys.stderr)
        return [], "Не удалось разобрать ответ"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def publication_day(post):
    if post.published_at:
        return datetime.fromisoformat(post.published_at.replace("Z", "+00:00")).astimezone(MOSCOW).date()
    return None


def reconcile_schedule(event, post, single):
    """Keep the original card even if the source's dates disagree."""
    if post is not None:
        event["event_status"] = post.event_status
        event["registration_closed"] = post.registration_closed
        if single and post.published_at and not post.event_status:
            stage = ongoing_round(post.text, publication_day(post))
            if stage and event.get("event_start") in (None, stage[0]):
                event.update(event_start=None, stage_start=stage[0], event_end=stage[1], event_status="running")
    end = event.get("event_end")
    if end:
        for field in ("registration_start", "registration_end"):
            if event.get(field) and event[field] > end:
                # Registration can continue after the start, but not after the finish.
                event[field] = None


def collect(sources, records, now, reader=read_source):
    editor = Editor()
    status, queue = [], []
    allowed = {s["url"] for s in sources}
    cutoff = (now.date() - timedelta(days=120)).isoformat()
    records = {url: row for url, row in records.items() if row["source_url"] in allowed}
    seen = {}
    validation = dict(accepted=0, rejected=0, duplicates=0, fallback=0)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for source, (posts, message) in zip(sources, pool.map(reader, sources)):
            valid = []
            for post in posts:
                try:
                    check_post(source, post)
                    valid.append(post)
                except (ValueError, TypeError, OverflowError):
                    validation["rejected"] += 1
            if posts and not valid:
                message = "Все записи не прошли проверку"
            posts = valid
            validation["accepted"] += len(posts)
            status.append(dict(name=source["name"], url=source["url"], status=message, count=len(posts)))
            print(source["name"], message, len(posts))
            if message == "ok" and source.get("page") == "grants":
                active = {p.url for p in posts}
                records = {url: row for url, row in records.items()
                           if row["source_url"] != source["url"] or url in active}
            for post in posts:
                if post.url in seen:
                    validation["duplicates"] += 1
                    continue
                seen[post.url] = post
                old = records.get(post.url, {})
                fingerprint = digest(post.text + "\n" + (post.kind or "") + "\n" + (post.original_url or ""))
                same = old.get("digest") == fingerprint
                if (same and old.get("reviewed") and old.get("version") == REVIEW_VERSION
                        and (not editor.provider or (old.get("provider"), old.get("model")) ==
                             (editor.provider, editor.model))):
                    continue
                day = publication_day(post) or now.date()
                card = scout(source, post, day)
                first_seen = old.get("first_seen") or now.isoformat()
                card["first_seen"] = first_seen
                if source.get("page") == "watch":
                    card["published_at"] = old.get("changed_at") if same else now.isoformat()
                # Public state stores the compact card and fingerprint, never the full post.
                records[post.url] = dict(source_url=source["url"], digest=fingerprint, model=editor.model,
                                         provider=editor.provider,
                                         version=REVIEW_VERSION, first_seen=first_seen,
                                         attempted=old.get("attempted") if same else None,
                                         changed_at=old.get("changed_at", first_seen) if same else now.isoformat(),
                                         keep_until=day.isoformat(), reviewed=False, events=[card])
                if post.text.strip():
                    queue.append((post, day, card))

    # Process new posts promptly, then work through the outstanding posts from each source in turn.
    groups = {}
    for entry in sorted(queue, key=lambda x: x[1], reverse=True):
        groups.setdefault(entry[2]["source"], []).append(entry)
    queue = [entry for row in zip_longest(*groups.values()) for entry in row if entry is not None]
    # Incomplete answers retry after unseen posts instead of monopolising the hourly budget.
    queue.sort(key=lambda entry: records[entry[0].url].get("attempted") or "")
    reviewed = editor.review(queue)
    for url in editor.attempted:
        records[url]["attempted"] = now.isoformat()
    for url, events in reviewed.items():
        first_seen = records[url]["first_seen"]
        for event in events:
            event["first_seen"] = first_seen
        records[url].update(events=events, reviewed=True)

    for url, row in records.items():
        post = seen.get(url)
        if post and len(row["events"]) == 1:
            reconcile_original(post, row["events"][0])
        for event in row["events"]:
            reconcile_schedule(event, post, len(row["events"]) == 1)
        last = [e[k] for e in row["events"] for k in ("registration_end", "event_start", "event_end") if e.get(k)]
        row["keep_until"] = max([row["keep_until"], *last])
    # Never discard posts that still appear in a live source, including static reference pages.
    records = {url: row for url, row in records.items() if url in seen or row["keep_until"] >= cutoff}
    unique = {}
    for url, row in records.items():
        for i, event in enumerate(row["events"]):
            # Also upgrade older entries that have left the public preview since the last run.
            event.pop("topics", None)
            event["kind"] = event.get("kind") or "Публикация"
            if not event.get("action"):
                event["action"] = fallback_action(event["title"], event["kind"], event["people"],
                                                  event.get("registration_end"))
            # Group only exact copies and preserve a link to each original. A media-only post is unique.
            key = (url if event["kind"] == "Медиа" else row["digest"], i)
            if key not in unique:
                unique[key] = dict(event, other_sources=[])
                continue
            validation["duplicates"] += 1
            main = unique[key]
            main["people"] = sorted(set(event["people"] + main["people"]))
            if event["url"] != main["url"]:
                main["other_sources"].append({"name": event["source"], "url": event["url"]})
    events = list(unique.values())
    stats = editor.stats(len(queue), events)
    print("Review", stats)
    validation["fallback"] = editor.rejected
    print("Проверка записей", validation)
    data = dict(updated_at=now.isoformat(), sources=status, events=events, review=stats, validation=validation)
    check_release(data)
    return data, records

def render(data, output=OUTPUT):
    output.mkdir(parents=True, exist_ok=True)
    for filename in ("index.html", "style.css", "app.js"):
        shutil.copyfile(ROOT / "web" / filename, output / filename)
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    (output / "data.js").write_text("window.EVENT_DATA = " + payload + ";\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Offline, synthetic events, separate output")
    args = parser.parse_args()
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    now = datetime.now(MOSCOW).replace(microsecond=0)
    if args.demo:
        from demo import demo_data
        render(demo_data(now, sources), ROOT / "dist" / "demo")
        print("dist/demo/index.html")
        return
    records = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    data, records = collect(sources, records, now)
    if not any(row["status"] == "ok" for row in data["sources"]):
        sys.exit("Все источники недоступны. Предыдущий выпуск сохранён.")
    render(data)
    if not any(e["verified"] for e in data["events"]):
        print("Обработка по локальным правилам. Нет карточек от ИИ.")
    STATE.parent.mkdir(exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(STATE)
    print(f"Карточек: {len(data['events'])}. Открыть dist/index.html")


if __name__ == "__main__":
    main()
