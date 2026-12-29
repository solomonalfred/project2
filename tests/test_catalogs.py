import json
import unittest
from datetime import date
from unittest.mock import patch

from bs4 import BeautifulSoup
import requests

from catalogs import CH, ODS, catalog_posts
from rules import classify


def soup(html):
    return BeautifulSoup(html, "html.parser")


def next_page(payload):
    data = json.dumps({"props": {"pageProps": payload}})
    return soup(f'<script id="__NEXT_DATA__">{data}</script>')


class CatalogTest(unittest.TestCase):
    @patch("catalogs._load")
    def test_changellenge(self, load):
        page = soup("""
        <article class="champ-card"><h3 class="champ-card__title"><a href="/cup/">Кубок</a></h3>
        <p class="champ-card__company">Банк</p></article>
        <article class="champ-card champ-card--archive">
        <h3 class="champ-card__title"><a href="/old/">Архив</a></h3></article>
        <article class="event-card"><div class="event-card__subtitle">МГУ • Лекция</div>
        <h3 class="event-card__title">Python</h3>
        <a class="event-card__link" href="https://example.org/form?id=1">Открыть</a></article>
        <a class="nmp-card--vacancy" href="/job/"><h3>Стажёр ML</h3></a>
        <a class="nmp-card--vacancy" href="/other/"><h3>Python-разработчик</h3></a>
        """)
        cup = soup("""
        <div class="tn-atom">08.11.2027 23:59</div><div class="tn-atom">Дедлайн регистрации</div>
        <div class="tn-atom">09.11.2027</div><div class="tn-atom">Старт первого тура</div>
        <div class="tn-atom">16.11.2027</div><div class="tn-atom">Дедлайн сдачи решений</div>
        <div class="tn-atom">22.11.2027</div><div class="tn-atom">Финал</div>
        <div class="event-sidebar"><div class="char">
        <span class="char-title">Дата начала регистрации</span>
        <span class="char-description">1 ноября 2027</span></div></div>
        """)
        load.side_effect = lambda url: cup if url.endswith("/cup/") else page
        result = {p.url: p.text for p in catalog_posts({"page": "changellenge"})}
        self.assertEqual(set(result), {CH + "/cup/", CH + "/job/", "https://example.org/form?id=1"})
        self.assertTrue(all(call.args[0].startswith(CH + "/") for call in load.call_args_list))
        card = classify(result[CH + "/cup/"], date(2027, 11, 1))
        self.assertEqual(card["kind"], "Кейс-чемпионат")
        self.assertEqual(card["registration_start"], "2027-11-01")
        self.assertEqual(card["registration_end"], "2027-11-08")
        self.assertEqual(card["event_start"], "2027-11-09")
        self.assertEqual(card["event_end"], "2027-11-22")
        self.assertIn("Лекция", result["https://example.org/form?id=1"])
        self.assertIn("Стажировка", result[CH + "/job/"])

    @patch("catalogs._load")
    def test_ods(self, load):
        contest = {"slug": "cup", "title": "ML Cup", "status": {"is_registration_available": True},
                   "dates": {"start_date": "2027-03-10T22:00:00Z", "final_date": "2027-03-12"}}
        course = {"slug": "ml", "title": "Курс ML", "is_available": True, "is_published": True,
                  "is_announced": True}
        pages = {
            "/competitions": {"activePageData": {"competitions": [
                contest, dict(contest, slug="closed", status={"is_finished": True})]}},
            "/competitions/cup": {"competition": {"registration": {"description": "Приём заявок до 1 марта 2027"}}},
            "/events": {"activePageData": {"events": [{"slug": "a", "title": "Лекция", "status": "announced"}]}},
            "/events/a": {"event": {"content": [{"content": "Выступит Иван Оселедец"}]}},
            "/tracks": {"courses": {"groups": [{"title": "ODS Course Season 25",
                                                "courses": [course, dict(course, slug="full")]}]}},
            "/tracks/ml": {"track": {"registration": {"description": "Регистрация с 1 по 5 января 2027"}}},
            "/tracks/full": {"track": {"registration": {"is_limit_exceed": True}}},
            "/jobs": {"vacancies": {"vacancies": [{"id": 1, "status": "Published", "title": "Стажёр Python"}]}},
            "/jobs/1": {"vacancy": {"company_name": "Сбер"}},
        }

        def download(url):
            if url == ODS + "/tasks":
                raise requests.Timeout()
            return next_page(pages[url.removeprefix(ODS)])

        load.side_effect = download
        with self.assertLogs(level="WARNING"):
            result = {p.url.removeprefix(ODS): p.text for p in catalog_posts({"page": "ods"})}
        self.assertEqual(set(result), {"/competitions/cup", "/events/a", "/tracks/ml", "/jobs/1"})
        card = classify(result["/competitions/cup"], date(2027, 1, 1))
        self.assertEqual(card["registration_end"], "2027-03-01")
        self.assertEqual(card["event_start"], "2027-03-11")
        self.assertEqual(card["event_end"], "2027-03-12")
        self.assertIn("Оселедец", result["/events/a"])
        self.assertIn("Сбер", result["/jobs/1"])
