"""Проверки на маленьких примерах без запросов к сайту."""

import json
from datetime import date
import unittest

from bs4 import BeautifulSoup
from channels import CHANNELS, collect_channels, posts
from dates import Dates, changellenge_dates, post_dates, text_dates
from ods import ODS, collect_ods, page_data
from parser import COMPANIES, HACK, TECH, championship_cards, event_cards, render, vacancies


class ParserTests(unittest.TestCase):
    def test_internship(self):
        html = """
        <article class="event-card">
            <div class="event-card__subtitle">МТС • Стажировка</div>
            <h3 class="event-card__title">Старт в IT</h3>
            <a class="event-card__link" href="/event/start/?src=home"></a>
        </article>"""
        soup = BeautifulSoup(html, "html.parser")
        self.assertEqual(list(event_cards(soup)), [
            ("Стажировка", "МТС", "Старт в IT", "https://changellenge.com/event/start/")
        ])
        soup.select_one("div").string = "МТС • Вебинар"
        self.assertEqual(list(event_cards(soup)), [])

    def test_only_technical_internships(self):
        html = """
        <a class="nmp-card--vacancy" href="/vacancy/ml/"><h3>Стажёр ML</h3></a>
        <a class="nmp-card--vacancy" href="/vacancy/dev/"><h3>Python-разработчик</h3></a>
        <a class="nmp-card--vacancy" href="/vacancy/hr/"><h3>Стажер HR</h3></a>"""
        self.assertEqual(list(vacancies(BeautifulSoup(html, "html.parser"))),
                         [("https://changellenge.com/vacancy/ml/", "Стажёр ML")])

    def test_changellenge_courses(self):
        html = """
        <article class="event-card">
            <div class="event-card__subtitle">VK • Курс</div>
            <h3 class="event-card__title">Курс-сериал от VK Education</h3>
            <a class="event-card__link" href="/event/course/?src=site_events"></a>
        </article>"""
        soup = BeautifulSoup(html, "html.parser")
        for kind in ("Курс", "Школа"):
            soup.div.string = f"VK • {kind}"
            self.assertEqual(list(event_cards(soup)), [
                ("Курс", "VK", "Курс-сериал от VK Education", "https://changellenge.com/event/course/")
            ])
        text = "Старт программы — 10 января 2027. Окончание курса 1 марта 2027. Запись до 31.12.2026"
        self.assertEqual(text_dates(text), Dates(date(2027, 1, 10), date(2027, 3, 1), date(2026, 12, 31)))

    def test_course_topic(self):
        self.assertIsNone(TECH.search("Бизнес-школа. Программа, разработанная совместно с университетом"))
        self.assertTrue(TECH.search("Разработка приложений"))
        self.assertTrue(TECH.search("Собери собственный ИИ-сервис"))

    def test_hackathon(self):
        html = """
        <article class="champ-card">
            <p class="champ-card__company">Банк</p>
            <h3 class="champ-card__title"><a href="/championships/ml/">ML-хакатон</a></h3>
        </article>"""
        soup = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(list(championship_cards(soup))), 1)
        soup.article["class"].append("champ-card--archive")
        self.assertEqual(list(championship_cards(soup)), [])
        with self.assertRaises(ValueError):
            list(championship_cards(BeautifulSoup("<p>Ошибка</p>", "html.parser")))

    def test_three_separate_dates(self):
        timeline = """
        <div class="tn-atom">08.11.2026 23:59</div><div class="tn-atom">Дедлайн регистрации</div>
        <div class="tn-atom">09.11.2026 14:00</div><div class="tn-atom">Старт первого тура</div>
        <div class="tn-atom">16.11.2026 14:00</div><div class="tn-atom">Дедлайн сдачи решений</div>
        <div class="tn-atom">22.11.2026</div><div class="tn-atom">Финал</div>"""
        dates = changellenge_dates(BeautifulSoup(timeline, "html.parser"))
        self.assertEqual(dates, Dates(date(2026, 11, 9), date(2026, 11, 22), date(2026, 11, 8)))
        rows = {"https://changellenge.com/hack/": ("Хакатон", "Банк", "Hack", "Москва", dates)}
        report = render(rows.items(), "", date(2026, 11, 8))
        self.assertIn("| Начало | Окончание | Дедлайн регистрации |", report)
        self.assertIn("| 09.11.2026 | 22.11.2026 | 08.11.2026 |", report)
        self.assertNotIn("[Hack]", render(rows.items(), report, date(2026, 11, 9)))

    def test_description_dates(self):
        text = "Стажировка с 15 декабря 2026 по 31 января 2027. Приём заявок до 02.12.2026"
        self.assertEqual(text_dates(text), Dates(date(2026, 12, 15), date(2027, 1, 31), date(2026, 12, 2)))
        self.assertEqual(text_dates("Длительность 3 месяца. Опубликовано 15 декабря 2026."), Dates())
        self.assertIsNone(text_dates("Регистрация до 01.01.2027 и регистрация до 02.01.2027").deadline)

    def test_deadline_and_new_links(self):
        html = """<div class="event-sidebar"><div class="char">
                  Дата окончания регистрации <p class="char-description">1 января 2027</p>
                  </div></div>"""
        dates = changellenge_dates(BeautifulSoup(html, "html.parser"))
        self.assertEqual(dates, Dates(deadline=date(2027, 1, 1)))
        rows = {"https://changellenge.com/event/ml/": ("Хакатон", "Банк", "ML", "Онлайн", dates)}
        first = render(rows.items(), "", date(2026, 12, 29))
        self.assertIn("🟢 [ML]", first)
        second = render(rows.items(), first, date(2026, 12, 30))
        self.assertIn("| 🟡 [ML]", second)
        self.assertIn("[ML]", render(rows.items(), second, dates.deadline))
        self.assertNotIn("[ML]", render(rows.items(), second, date(2027, 1, 2)))


class ChannelTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 21)
        self.pages = {name: ["Обычная новость"] for name in CHANNELS}

    def download(self, url):
        name = url.split("/")[-1]
        html = ""
        for number, body in enumerate(self.pages[name], 1):
            html += f"""
                <div class="tgme_widget_message" data-post="{name}/{number}">
                    <div class="tgme_widget_message_text">{body}</div>
                    <time datetime="2026-12-10T18:30:00Z"></time>
                </div>"""
        return BeautifulSoup(html, "html.parser")

    def report(self):
        rows = collect_channels(self.download, COMPANIES, TECH, self.today)
        return render(rows, "", self.today)

    def test_two_channels_same_announcement(self):
        post = "🏁 <b>Хакатон по ML</b><br>Онлайн. 29 января – 1 февраля 2027<br>Регистрация команды"
        self.pages["hackathonsrus"] = [post]
        self.pages["hackathons"] = [post, "Итоги хакатона по ML<br>Регистрация завершена",
                                    "Лекция об ИИ<br>Регистрация открыта<br>#хакатон #ML"]
        report = self.report()
        self.assertIn("Хакатоны (1)", report)
        self.assertIn("[Хакатон по ML](https://t.me/hackathonsrus/1)", report)
        self.assertIn("| Онлайн | 29.01.2027 | 01.02.2027 | — |", report)
        self.assertIn("[@hackathons](https://t.me/s/hackathons) — 0", report)

    def test_several_offers_in_one_post(self):
        self.pages["postypashki_old"] = [
            "События<br>1️⃣ Стажировка Авито<br>DS. Подать заявку до 10 декабря"
            "<br>2️⃣ Стажировка Яндекс<br>Для участия нужен Python"
            "<br>3️⃣ Школа 21 Сбера<br>Программирование. Запись до 5 января"]
        report = self.report()
        self.assertNotIn("Стажировка Авито", report)
        self.assertIn("Стажировка Яндекс", report)
        self.assertIn("Школа 21 Сбера", report)
        self.assertIn("05.01.2027", report)
        self.assertEqual(report.count("](https://t.me/postypashki_old/1)"), 2)

    def test_registration_period(self):
        text = "Регистрация с 27 декабря по 8 января.\nХакатон 11–14 января"
        self.assertEqual(post_dates(text, self.today),
                         Dates(date(2027, 1, 11), date(2027, 1, 14), date(2027, 1, 8)))
        self.assertEqual(post_dates("Хакатон 11–14 января, регистрация с 27 декабря по 8 января", self.today),
                         post_dates(text, self.today))
        self.assertEqual(post_dates("До 10 декабря идёт набор", self.today).deadline, date(2026, 12, 10))

    def test_no_old_or_closed_offers(self):
        self.pages["hackathons"] = ["Соревнование по ML<br>Регистрация уже закрыта",
                                    "Хакатон по Java<br>Регистрация открыта"]
        self.assertIn("Хакатоны (1)", self.report())
        self.assertIn("ML-соревнования (0)", self.report())
        self.today = date(2027, 1, 15)
        self.assertIn("Хакатоны (0)", self.report())
        with self.assertRaises(ValueError):
            list(posts(BeautifulSoup("<p>Ошибка</p>", "html.parser"), "hackathons"))


class ODSTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 21)
        self.pages = {
            "/competitions": {"activePageData": {"competitions": []}},
            "/tasks": {"activePageData": {"competitions": []}},
            "/events": {"activePageData": {"events": []}},
            "/jobs": {"vacancies": {"vacancies": []}},
            "/tracks": {"courses": {"groups": []}},
        }

    def download(self, url):
        data = self.pages[url.removeprefix(ODS)]
        payload = json.dumps({"props": {"pageProps": data}})
        return BeautifulSoup(f'<script id="__NEXT_DATA__">{payload}</script>', "html.parser")

    def collect(self):
        return collect_ods(self.download, COMPANIES, HACK, TECH, self.today)

    def test_empty_and_broken_catalog(self):
        self.assertEqual(self.collect(), {})
        with self.assertRaises(ValueError):
            page_data(BeautifulSoup("<h1>Ошибка</h1>", "html.parser"))

    def test_course_registration(self):
        course = {"slug": "ml", "title": "Курс ML", "is_private": False, "is_available": True,
                  "is_published": True, "start_dt": "2027-01-10", "end_dt": "2027-05-01"}
        courses = [course, dict(course, slug="old", start_dt="2026-01-10", end_dt="2026-05-01"),
                   dict(course, slug="full"), dict(course, slug="private", is_private=True),
                   dict(course, slug="nlp", title="NLP", start_dt="2026-09-15", end_dt="2026-12-31")]
        self.pages["/tracks"]["courses"]["groups"] = [
            {"title": "ODS Course Season 27", "courses": courses},
            {"title": "Data Fest", "courses": [dict(course, slug="conference")]}]
        self.pages["/tracks/ml"] = {"track": {"registration": {"description": "Приём заявок до 28 декабря 2026"}}}
        self.pages["/tracks/full"] = {"track": {"registration": {"is_limit_exceed": True}}}
        self.pages["/tracks/nlp"] = {"track": {"registration": {"is_limit_exceed": False}}}
        rows = self.collect()
        self.assertEqual(set(rows), {ODS + "/tracks/ml", ODS + "/tracks/nlp"})
        report = render(rows.items(), "", self.today)
        self.assertIn("Курсы и школы (2)", report)
        self.assertIn("| 10.01.2027 | 01.05.2027 | 28.12.2026 | ODS |", report)
        self.assertIn("Курс уже идёт, запись нужно уточнить", report)
        self.assertIn("| 15.09.2026 | 31.12.2026 | — | ODS |", report)
        self.assertNotIn("[Курс ML]", render(rows.items(), report, date(2026, 12, 29)))

    def test_active_only(self):
        contest = {"slug": "cup", "title": "ML Cup",
                   "status": {"is_finished": False, "is_registration_available": True},
                   "dates": {"start_date": "2026-12-29T22:00:00Z", "final_date": "2027-01-02T22:00:00Z"}}
        closed = dict(contest, slug="closed", status={"is_finished": True})
        self.pages["/competitions"]["activePageData"]["competitions"] = [contest, closed]
        self.pages["/tasks"]["activePageData"]["competitions"] = [
            dict(contest, slug="homework", title="Домашнее задание по ML"),
            dict(contest, slug="hack", title="Хакатон по ML")]
        self.pages["/events"]["activePageData"]["events"] = [
            {"title": "Вебинар Python", "status": "announced"},
            {"title": "AI Hack", "slug": "ai", "status": "announced",
             "start_dt": "2027-01-05T07:00:00Z", "end_dt": "2027-01-06T09:00:00Z"}]
        self.pages["/competitions/cup"] = {"competition": {}}
        self.pages["/tasks/hack"] = {"competition": {}}
        self.pages["/events/ai"] = {"event": {"content": [{"content": "<p>Регистрация до 2 января 2027</p>"}]}}
        rows = self.collect()
        self.assertEqual(set(rows), {ODS + "/competitions/cup", ODS + "/tasks/hack", ODS + "/events/ai"})
        self.assertEqual(rows[ODS + "/competitions/cup"][4], Dates(date(2026, 12, 30), date(2027, 1, 3)))
        report = render(rows.items(), "", date(2027, 1, 1))
        self.assertIn("| 30.12.2026 | 03.01.2027 | — | ODS |", report)
        self.assertIn("| 05.01.2027 | 06.01.2027 | 02.01.2027 | ODS |", report)
        self.assertNotIn("🟡 [ML Cup]", report)
        self.assertIn("🟡 [AI Hack]", report)
        self.assertNotIn("[ML Cup]", render(rows.items(), report, date(2027, 1, 4)))
        self.assertIn("Хакатоны (2)", report)
        self.assertIn("ML-соревнования (1)", report)

    def test_employer_and_internship(self):
        job = {"id": "1", "status": "Published", "title": "Стажёр ML"}
        self.pages["/jobs"]["vacancies"]["vacancies"] = [
            job, dict(job, id="2", title="Senior ML Engineer"), dict(job, id="3", status="Closed")]
        details = dict(job, company_name="Сбер", cities=["Москва"])
        self.pages["/jobs/1"] = {"vacancy": details}
        rows = self.collect()
        self.assertEqual(rows[ODS + "/jobs/1"], ("Стажировка", "Сбер", "Стажёр ML", "Москва", Dates()))
        details["company_name"] = "Другая компания"
        self.assertEqual(self.collect(), {})


if __name__ == "__main__":
    unittest.main()
