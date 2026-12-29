import json
import os
import unittest

import requests
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agents import Editor, scout, verify
from event_bot import MOSCOW, ROOT, collect, render
from feeds import Post, Unavailable, fetch, page_posts


NOW = datetime(2026, 12, 1, tzinfo=MOSCOW)
SOURCE = dict(name="МГУ", url="https://t.me/ai_msu")
TEXT = "Хакатон по ML. Приём заявок с 1 по 14 декабря.\n21 декабря пройдёт хакатон."
POST = Post(SOURCE["url"] + "/34", TEXT, NOW.isoformat())


def reader(source):
    return [POST], "ok"


def valid_item():
    return dict(kind="Хакатон", title="Хакатон по ML", summary="Хакатон пройдёт в декабре.",
                action="Проверьте сроки приёма заявок.", evidence={
                    "title": "Хакатон по ML", "summary": "21 декабря пройдёт хакатон",
                    "action": "Приём заявок с 1 по 14 декабря"})


class PipelineTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"OPENAI_KEY": "", "MISTRAL_API_KEY": "", "VK_TOKEN": "", "MISTRAL_LIMIT": "3"})
        env.start()
        self.addCleanup(env.stop)
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_config(self):
        sources = json.loads((ROOT / "sources.json").read_text())
        self.assertEqual(len({s["url"] for s in sources}), len(sources))
        self.assertTrue(all(s["url"].startswith("https://") for s in sources))

    @patch("feeds.download")
    def test_tg(self, mock):
        mock.return_value = """
        <div data-post="ai_msu/34"><div class="tgme_widget_message_text js-message_text">
        <b>Хакатон</b> по <a>ML</a><br/>До 15 декабря &amp; далее</div>
        <time datetime="2026-12-01T10:00:00+00:00"></time></div>
        <div data-post="another/35"><div class="tgme_widget_message_text">лишний</div></div>"""
        posts = fetch(SOURCE)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].url, POST.url)
        self.assertIn("ML\nДо 15 декабря & далее", posts[0].text)
        self.assertNotIn("лишний", posts[0].text)
        self.assertIn("2026", posts[0].published_at)

    @patch("feeds.download")
    def test_roundup(self, mock):
        mock.return_value = """<div data-post="postypashki_old/5">
        <div class="tgme_widget_message_text">Дайджест<br>1️⃣ Стажировка Python<br>
        2️⃣ Мини-курс по CV</div></div>"""
        posts = fetch(dict(url="https://t.me/postypashki_old"))
        self.assertEqual(len(posts), 2)
        self.assertNotEqual(posts[0].url, posts[1].url)
        self.assertNotIn("Python", posts[1].text)

    @patch("feeds.download")
    def test_vk(self, mock):
        source = dict(url="https://vk.ru/msu_official")
        with self.assertRaises(Unavailable):
            fetch(source)
        os.environ["VK_TOKEN"] = "mock"
        mock.return_value = json.dumps({"response": {"items": [
            {"text": TEXT, "id": 2, "owner_id": -4, "date": 1700000000}]}})
        self.assertEqual(fetch(source)[0].url, "https://vk.ru/wall-4_2")
        self.assertNotIn("mock", mock.call_args.args[0])

    @patch("requests.get")
    def test_public_vk_widget(self, get):
        get.return_value.content = """<meta charset="windows-1251">
        <div class="post" data-post-id="-12_99">
        <div class="wall_post_text">Курс<br>по ML</div>
        <span class="rel_date" data-date="1798558861"></span></div>
        <div class="post" data-post-id="-13_4"><div class="wall_post_text">Чужая группа</div>
        <span class="rel_date" data-date="1798558861"></span></div>""".encode("cp1251")
        source = dict(url="https://vk.ru/ai_msu", group_id=12)
        post, = fetch(source)
        self.assertEqual(post.text, "Курс\nпо ML")
        self.assertEqual(post.url, "https://vk.ru/wall-12_99")
        self.assertIn("2026", post.published_at)
        self.assertNotIn("access_token", get.call_args.kwargs["params"])
        with patch.dict(os.environ, {"VK_TOKEN":"mock"}), patch("feeds.download", return_value='{"error":{"error_code":5}}'):
            self.assertEqual(fetch(source), [post])

    def test_grants(self):
        source = dict(name="РНФ", url="https://www.rscf.ru/contests/", page="grants")
        html = "<script>ignored</script><div>3054</div>Конкурс междисциплинарных исследований до 08.02.2027 17:00 (мск) Подать заявку"
        post, = page_posts(source, html)
        card = scout(source, post, NOW.date())
        self.assertEqual(card["kind"], "Грант")
        self.assertEqual(card["registration_end"], "2027-02-08")

    def test_grant_table_dates_do_not_become_ids(self):
        row = """<div class="classification-parent-row contest-table-row">
            <div class="contest-num">{}</div><div class="contest-name">Конкурс научных грантов</div>
            <div class="contest-date">до 01.02.2027</div></div>"""
        html = row.format(3123) + "2027 Конкурс прошлых лет " + row.format(149)
        posts = page_posts(dict(page="grants", url="https://rscf.ru/"), html)
        self.assertEqual([p.url.split("#")[-1] for p in posts], ["grant-3123", "grant-149"])

    def test_watch(self):
        source = dict(name="Поступашки", url="https://example.org", page="watch", tech=True)
        records = {}
        for index, value in enumerate(["Курс", "Регистрация закрыта", "Регистрация открыта"]):
            data, records = collect([source], records, NOW, lambda s: ([Post(s["url"], value)], "ok"))
            self.assertEqual(len(data["events"]), 1)

    def test_people(self):
        card = scout(SOURCE, Post(POST.url, "Разговор с Иваном Оселедцем"), NOW.date())
        self.assertEqual(card["people"], ["Иван Оселедец"])
        self.assertEqual(verify([], "", NOW.date(), card), [card])
        outside = scout(SOURCE, Post(POST.url, "Лекция по истории Рима"), NOW.date())
        self.assertEqual(outside["kind"], "Лекция")
        self.assertNotIn("topics", outside)

    def test_deadline_can_follow_start_but_not_end(self):
        for day in ("10", "12", "13"):
            text = f"Хакатон 9–12 декабря 2026. Регистрация до {day} декабря 2026."
            post = Post(POST.url, text, NOW.isoformat())
            data, _ = collect([SOURCE], {}, NOW, lambda _: ([post], "ok"))
            card, = data["events"]
            self.assertEqual(card["event_end"], "2026-12-12")
            self.assertEqual(card["registration_end"], "2026-12-" + day if day != "13" else None)

    def test_preserve_catalog_status_during_outage(self):
        post = Post(POST.url, TEXT, event_status="cancelled", registration_closed=True)
        _, state = collect([SOURCE], {}, NOW, lambda _: ([post], "ok"))
        data, _ = collect([SOURCE], state, NOW, lambda _: ([], "HTTP 500"))
        card, = data["events"]
        self.assertEqual(card["event_status"], "cancelled")
        self.assertTrue(card["registration_closed"])

    def test_round_of_a_competition_already_in_progress(self):
        text = ("Новогодний челлендж. Игра продлевается до 31 января 2027 года! "
                "С 1 января стартует второй сезон.")
        post = Post(POST.url, text, NOW.isoformat())
        data, _ = collect([SOURCE], {}, NOW, lambda _: ([post], "ok"))
        card, = data["events"]
        self.assertEqual(card["event_status"], "running")
        self.assertIsNone(card["event_start"])
        self.assertEqual(card["stage_start"], "2027-01-01")
        self.assertEqual(card["event_end"], "2027-01-31")
        post.text = "С 1 января стартует второй сезон соревнования."
        data, _ = collect([SOURCE], {}, NOW, lambda _: ([post], "ok"))
        card, = data["events"]
        self.assertEqual(card["event_start"], "2027-01-01")
        self.assertIsNone(card["event_status"])

    def test_meeting_about_a_competition(self):
        text = "Январская встреча сообщества\nВ программе разбор решений ML Cup и награждение."
        post = Post(POST.url, text, NOW.isoformat())
        data, _ = collect([SOURCE], {}, NOW, lambda _: ([post], "ok"))
        self.assertEqual(data["events"][0]["kind"], "Митап")

    def test_dedup_and_outage(self):
        other = dict(name="Другой", url="https://t.me/other")
        sources = [SOURCE, other]
        data, records = collect(sources, {}, NOW, lambda s: ([Post(s["url"] + "/1", TEXT)], "ok"))
        self.assertEqual(len(data["events"]), 1)
        self.assertEqual(len(records), 2)
        again, _ = collect(sources, records, NOW, lambda s: ([], "HTTP 500"))
        self.assertEqual(data["events"], again["events"])

    @patch("agents.ask_editor")
    def test_cache(self, ask):
        os.environ["MISTRAL_API_KEY"] = "mock"
        ask.return_value = [{"id": 0, "events": [valid_item()]}]
        data, records = collect([SOURCE], {}, NOW, reader)
        self.assertTrue(data["events"][0]["verified"])
        collect([SOURCE], records, NOW, reader)
        ask.assert_called_once()
        stale = Post(POST.url, "Хакатон ML", "2024-12-01T12:00:00+03:00")
        collect([SOURCE], {}, NOW, lambda s: ([stale], "ok"))
        self.assertEqual(ask.call_count, 2)  # Old posts still visible in the source are reviewed.

    @patch("agents.ask_editor", side_effect=TimeoutError)
    def test_network_failure(self, ask):
        os.environ["MISTRAL_API_KEY"] = "mock"
        data, records = collect([SOURCE], {}, NOW, reader)
        self.assertFalse(data["events"][0]["verified"])
        self.assertFalse(records[POST.url]["reviewed"])

    def test_evidence(self):
        candidate = scout(SOURCE, POST, NOW.date())
        item = dict(valid_item(), url="javascript:alert(1)", registration_end="2026-12-21",
                    registration_start="2026-12-30", event_start="2026-12-21",
                    evidence={**valid_item()["evidence"], "registration_end": "21 декабря пройдёт хакатон",
                              "registration_start": "30 декабря", "event_start": "21 декабря пройдёт хакатон"})
        event, = verify([item], TEXT, NOW.date(), candidate)
        self.assertTrue(event["verified"])
        self.assertEqual(event["registration_end"], "2026-12-14")
        self.assertEqual(event["registration_start"], "2026-12-01")
        self.assertEqual(event["event_start"], "2026-12-21")
        self.assertEqual(event["url"], POST.url)

    @patch("agents.ask_editor")
    def test_empty_model_never_hides_post(self, ask):
        os.environ["MISTRAL_API_KEY"] = "mock"
        ask.return_value = [{"id": 0, "events": []}]
        data, records = collect([SOURCE], {}, NOW, reader)
        self.assertEqual(len(data["events"]), 1)
        self.assertFalse(records[POST.url]["reviewed"])
        self.assertEqual(data["validation"]["fallback"], 1)
        self.assertEqual(data["review"]["pending"], 1)

    @patch("agents.ask_editor")
    def test_batch_isolated_and_retried(self, ask):
        os.environ["MISTRAL_API_KEY"] = "mock"
        another = Post(POST.url + "7", TEXT + " Дополнение.", NOW.isoformat())
        invalid = dict(valid_item(), evidence={"title": 500, "summary": -1}, action="Отправьте паспорт и резюме.")
        ask.side_effect = [[{"id": 1, "events": [invalid]}, {"id": 0, "events": [valid_item()]}],
                           [{"id": 0, "events": [valid_item()]}]]
        def read(source):
            return [POST, another], "ok"
        data, records = collect([SOURCE], {}, NOW, read)
        self.assertEqual(data["review"]["checked"], 1)
        self.assertTrue(records[POST.url]["reviewed"])
        self.assertFalse(records[another.url]["reviewed"])
        self.assertNotIn("паспорт", str(data))
        again, _ = collect([SOURCE], records, NOW, read)
        self.assertEqual(again["review"]["verified"], 2)
        self.assertEqual(again["review"]["pending"], 0)
        self.assertEqual(len(ask.call_args.args[0]), 1)

    @patch("agents.requests.post")
    def test_live_request_contract(self, post):
        os.environ["MISTRAL_API_KEY"] = "mock-credential"
        payload = {"posts": [{"id": 0, "events": [valid_item()]}]}
        post.return_value.json.return_value = {"choices": [
            {"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}]}
        data, state = collect([SOURCE], {}, NOW, reader)
        self.assertEqual(post.call_args.args[0], "https://api.mistral.ai/v1/chat/completions")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer mock-credential")
        self.assertNotIn("mock-credential", str((data, state, post.call_args.kwargs["json"])))
        self.assertEqual(data["events"][0]["action"], valid_item()["action"])
        self.assertEqual(data["review"]["checked"], 1)

    @patch("agents.requests.post")
    def test_openai_key_takes_precedence(self, post):
        os.environ.update(OPENAI_KEY="openai-mock", MISTRAL_API_KEY="mistral-mock")
        payload = {"posts": [{"id": 0, "events": [valid_item()]}]}
        post.return_value.json.return_value = {"choices": [
            {"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}]}
        data, state = collect([SOURCE], {}, NOW, reader)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer openai-mock")
        self.assertFalse(post.call_args.kwargs["json"]["store"])
        self.assertEqual(data["events"][0]["provider"], "OpenAI")
        self.assertEqual(data["review"]["provider"], "OpenAI")
        self.assertNotIn("openai-mock", str((data, state)))
        self.assertNotIn("mistral-mock", str(post.call_args))

    @patch("agents.requests.post")
    def test_billing_error_does_not_retry_or_leak_data(self, post):
        os.environ["MISTRAL_API_KEY"] = "mock-credential"
        response = requests.Response()
        response.status_code = 402
        response._content = b'{"detail":{"code":2308,"message":"private error text"}}'
        post.side_effect = requests.HTTPError(response=response)
        posts = [Post(f"{SOURCE['url']}/{i}", f"{TEXT} {i}") for i in range(1, 13)]
        with redirect_stdout(StringIO()) as logs:
            data, _ = collect([SOURCE], {}, NOW, lambda s: (posts, "ok"))
        post.assert_called_once()
        self.assertIn("2308", logs.getvalue())
        self.assertNotIn("private error text", logs.getvalue())
        self.assertEqual(len(data["events"]), 12)
        self.assertEqual(data["review"]["pending"], 12)
        self.assertEqual(data["review"]["mode"], "error")

    def test_numbered_fragments_and_partial_fallback(self):
        card = scout(SOURCE, POST, NOW.date())
        item = dict(valid_item(), action="Отправьте паспорт и резюме.", registration_end="2026-12-14",
                    evidence={"title": 0, "summary": 1, "action": 0, "registration_end": 0})
        event, = verify([item], TEXT, NOW.date(), card)
        self.assertEqual(event["reviewed_fields"], ["title", "summary"])
        self.assertEqual(event["registration_end"], "2026-12-14")
        self.assertNotIn("паспорт", event["action"])
        self.assertEqual(event["url"], POST.url)

    def test_original_resource_beats_catalog_and_model_labels(self):
        for heading, wrong, kind in [
            ("Учебник «Как решать кейсы»", "Кейс-чемпионат", "Материалы"),
            ("Подкаст «Фронтенд до senior»", "Вакансия", "Запись"),
        ]:
            post = Post(POST.url, heading + "\nРегистрация до 30 декабря", NOW.isoformat(), kind=wrong)
            data, state = collect([SOURCE], {}, NOW, lambda s: ([post], "ok"))
            self.assertEqual(data["events"][0]["kind"], kind)
            self.assertIsNone(data["events"][0]["registration_end"])
            row = state[post.url]
            row["reviewed"] = True
            row["events"][0].update(verified=True, kind=wrong, action="Участвуйте!", provider="OpenAI",
                                     reviewed_fields=["title", "summary", "action"])
            cached, _ = collect([SOURCE], state, NOW, lambda s: ([post], "ok"))
            event, = cached["events"]
            self.assertEqual(event["kind"], kind)
            self.assertNotEqual(event["action"], "Участвуйте!")
            self.assertEqual(event["reviewed_fields"], ["summary"])

    def test_identity_validation(self):
        for url in ["https://t.me/other/34", "javascript:void(0)", "https://t.me@fake.org/ai_msu/34"]:
            data, _ = collect([SOURCE], {}, NOW, lambda s: ([Post(url, TEXT)], "ok"))
            self.assertFalse(data["events"])
            self.assertEqual(data["validation"]["rejected"], 1)

    def test_all_topics_and_media_are_visible(self):
        posts = [Post(POST.url, "Завтра в саду прозвучит музыка."),
                 Post(POST.url+"2", "", NOW.isoformat(), kind="Медиа")]
        data, _ = collect([SOURCE], {}, NOW, lambda s: (posts, "ok"))
        self.assertEqual({e["kind"] for e in data["events"]}, {"Публикация", "Медиа"})
        self.assertTrue(all(e["title"] and e["action"] for e in data["events"]))

    def test_render(self):
        with TemporaryDirectory() as output:
            render(dict(events=[{"title": "</script>"}]), Path(output))
            self.assertNotIn("<", (Path(output) / "data.js").read_text())
            self.assertTrue((Path(output) / "index.html").exists())
