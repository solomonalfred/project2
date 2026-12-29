import os
import unittest
from datetime import datetime
from unittest.mock import patch

from agents import scout
from event_bot import MOSCOW, collect
from feeds import Post


NOW = datetime(2026, 12, 29, tzinfo=MOSCOW)
ODS = dict(name="Open Data Science", url="https://ods.ai/competitions", page="ods")
URL = "https://ods.ai/tracks/example"


class CatalogDatesTest(unittest.TestCase):
    def test_undated_catalog_does_not_infer_a_year_from_the_crawl(self):
        post = Post(URL, "Курс ML\n27 марта — 22 мая\nРегистрация до 2 апреля")
        card = scout(ODS, post, NOW.date())
        self.assertIsNone(card["event_start"])
        self.assertIsNone(card["event_end"])
        self.assertIsNone(card["registration_end"])
        post.published_at = NOW.isoformat()
        dated = scout(ODS, post, NOW.date())
        self.assertEqual(dated["event_start"], "2027-03-27")
        self.assertEqual(dated["event_end"], "2027-05-22")

    def test_explicit_year_in_prose_or_one_end_of_range(self):
        post = Post(URL, "Хакатон\nРегистрация с 15 по 18 декабря 2026\n"
                         "28 декабря — 3 января 2027\nРегистрация до 1 марта")
        card = scout(ODS, post, NOW.date())
        self.assertEqual(card["registration_start"], "2026-12-15")
        self.assertEqual(card["registration_end"], "2026-12-18")
        self.assertEqual(card["event_start"], "2026-12-28")
        self.assertEqual(card["event_end"], "2027-01-03")

    def test_structured_dates_win_over_conflicting_prose(self):
        post = Post(URL, "Соревнование\nДата проведения 2023-02-07\nОкончание мероприятия 2023-04-02\n"
                         "Начало регистрации 2023-01-10\nРегистрация до 2023-02-01\n"
                         "Регистрация с 5 по 9 января 2024\nХакатон пройдёт 10–20 января 2024")
        card = scout(ODS, post, NOW.date())
        self.assertEqual(card["event_start"], "2023-02-07")
        self.assertEqual(card["event_end"], "2023-04-02")
        self.assertEqual(card["registration_start"], "2023-01-10")
        self.assertEqual(card["registration_end"], "2023-02-01")

    @patch.dict(os.environ, {"OPENAI_KEY": "mock", "OPENAI_LIMIT": "1"})
    @patch("agents.ask_editor")
    def test_model_and_reviewed_cache(self, ask):
        post = Post(URL, "Соревнование по ML\nДата проведения 2027-05-07\n"
                         "Окончание мероприятия 2027-06-02\nРегистрация до 2 апреля")
        item = dict(kind="Соревнование", title="Соревнование по ML", registration_end="2027-04-02",
                    evidence={"title": 0, "registration_end": 3})
        ask.return_value = [{"id": 0, "events": [item]}]

        def reader(source):
            return [post], "ok"

        data, state = collect([ODS], {}, NOW, reader)
        self.assertIsNone(ask.call_args.args[0][0]["reference_date"])
        self.assertTrue(data["events"][0]["verified"])
        self.assertIsNone(data["events"][0]["registration_end"])
        # Simulate previously reviewed data kept under the same review version.
        state[URL]["events"][0].update(registration_end="2027-04-02", event_start=None)
        refreshed, state = collect([ODS], state, NOW, reader)
        ask.assert_called_once()
        self.assertEqual(refreshed["events"][0]["event_start"], "2027-05-07")
        self.assertIsNone(state[URL]["events"][0]["registration_end"])
