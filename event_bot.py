"""Event Бот. One idempotent collection cycle and a static Pages build."""
import argparse
import hashlib
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo

from agents import Editor, MODEL, scout
from feeds import Unavailable, fetch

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


def reference_day(post, now):
    if post.published_at:
        return datetime.fromisoformat(post.published_at.replace("Z", "+00:00")).astimezone(MOSCOW).date()
    return now.date()


def collect(sources, records, now, reader=read_source):
    editor = Editor()
    status, queue = [], []
    allowed = {s["url"] for s in sources}
    cutoff = (now.date() - timedelta(days=120)).isoformat()
    records = {url: row for url, row in records.items()
               if row["source_url"] in allowed and row["keep_until"] >= cutoff}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for source, (posts, message) in zip(sources, pool.map(reader, sources)):
            status.append(dict(name=source["name"], url=source["url"], status=message, count=len(posts)))
            print(source["name"], message, len(posts))
            if message == "ok" and source.get("page") == "grants":
                # RSCF lists only open calls. Discard entries removed from a complete listing.
                active = {p.url for p in posts}
                records = {url: row for url, row in records.items()
                           if row["source_url"] != source["url"] or url in active}
            for post in posts:
                day = reference_day(post, now)
                fingerprint = digest(post.text)
                row = records.get(post.url)
                same = bool(row and row["digest"] == fingerprint)
                page = source.get("page")
                if page == "watch":
                    if not row:
                        records[post.url] = dict(source_url=source["url"], digest=fingerprint,
                                                 events=[], reviewed=True, keep_until=now.date().isoformat())
                        continue
                    if same:
                        continue
                if same and row["reviewed"] and row.get("model") == MODEL:
                    continue
                candidate = scout(source, post, day)
                if not candidate:
                    records.pop(post.url, None)
                    continue
                if max([day.isoformat()] + [candidate[k] for k in ("registration_end", "event_start", "event_end")
                                            if candidate[k]]) < cutoff:
                    continue
                if page == "watch":
                    candidate["published_at"] = now.isoformat()
                priority = (bool(candidate["people"]), day, not same)
                queue.append((priority, source, post, day, candidate, fingerprint))

    for _, source, post, day, candidate, fingerprint in sorted(queue, key=lambda x: x[0], reverse=True):
        if source.get("page") == "watch":
            events, reviewed = [candidate], True
        else:
            events, reviewed = editor.review(candidate, post, day)
        last = max([day.isoformat()] + [e[key] for e in events for key in
                                        ("registration_end", "event_start", "event_end") if e[key]])
        previous = records.get(post.url, {})
        first_seen = previous.get("first_seen") or now.isoformat()
        for event in events:
            event["first_seen"] = first_seen
        records[post.url] = dict(source_url=source["url"], digest=fingerprint, model=MODEL, first_seen=first_seen,
                                 keep_until=last, reviewed=reviewed, events=events)

    unique = {}
    for row in records.values():
        if row["keep_until"] < cutoff:
            continue
        for event in row["events"]:
            # Exact reposts only. Different events in one digest keep separate cards.
            key = (row["digest"], event["title"].casefold())
            if key in unique:
                event = dict(event, people=sorted(set(event["people"] + unique[key]["people"])))
            unique[key] = event
    return dict(updated_at=now.isoformat(), sources=status, events=list(unique.values())), records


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
        print("Обработка по локальным правилам. Нет карточек Mistral.")
    STATE.parent.mkdir(exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(STATE)
    print(f"Карточек: {len(data['events'])}. Открыть dist/index.html")


if __name__ == "__main__":
    main()
