import unittest
from datetime import date

from rules import KINDS, PEOPLE, TOPICS, classify, mentioned_dates


TODAY = date(2026, 3, 10)


class ClassifyTest(unittest.TestCase):
    def test_kinds(self):
        for phrase, kind in [
            ("Приглашаем на ХАКАТОН по анализу данных", "Хакатон"),
            ("Приём заявок на кейс–чемпионат", "Кейс-чемпионат"),
            ("Открыт грантовый конкурс", "Грант"),
            ("Набираем стажёров", "Стажировка"),
            ("К участию в соревнованиях", "Соревнование"),
            ("Летняя школа искусственного интеллекта", "Научная школа"),
            ("Открытые лекции по алгоритмам", "Лекция"),
            ("Серия мини-курсов по машинному обучению", "Мини-курс"),
            ("Приёмная кампания ШАД", "Поступление"),
            ("ML internship", "Стажировка"),
            ("AI case competition", "Кейс-чемпионат"),
        ]:
            with self.subTest(phrase=phrase):
                self.assertIn(kind, KINDS)
                self.assertEqual(classify(phrase, TODAY)["kind"], kind)

    def test_topics(self):
        text = ("ML, DL, LLM, компьютерное зрение, DevOps, SQL, BI, "
                "алгоритмы, frontend, статистика, робототехника, CTF, QA, IT")
        self.assertEqual(set(classify(text, TODAY)["topics"]), set(TOPICS))
        for word in ("C++", "C#", "Python", "Kotlin", "JavaScript"):
            with self.subTest(word=word):
                self.assertIn("Программирование", classify(word, TODAY)["topics"])

    def test_names(self):
        for phrase in ("Д. Ватолина, А. Конушина, И. Оселедца",
                       "Ватолин, Конушин, Оселедец",
                       "Dmitriy Vatolin, Anton Konushin, Ivan Oseledets"):
            with self.subTest(phrase=phrase):
                item = classify(phrase, TODAY)
                self.assertEqual(item["people"], list(PEOPLE))
                self.assertEqual(item["kind"], "")

    def test_boundaries(self):
        item = classify("Курсовая, конкурсный. Билеты, email, html, Конушинская", TODAY)
        self.assertEqual(item["kind"], "")
        self.assertFalse(item["topics"])
        self.assertFalse(item["people"])

    def test_registration_separate_from_event(self):
        for text, expected in [
            ("Регистрация с 1 по 5 апреля 2026. Хакатон пройдет 15 апреля.",
             ("2026-04-01", "2026-04-05", "2026-04-15")),
            ("Курс пройдёт 13 июня. Старт регистрации 1 июня. Регистрация до 8 июня.",
             ("2026-06-01", "2026-06-08", "2026-06-13")),
            ("Хакатон 1–3 мая 2026. Срок подачи заявок до 14.04.2026.",
             (None, "2026-04-14", "2026-05-01")),
            ("С 12 по 15 мая пройдёт олимпиада. До 8 мая принимаются заявки.",
             (None, "2026-05-08", "2026-05-12")),
            ("Приём заявок: 03.03–25.03.2027, мероприятие — 12 апреля 2027",
             ("2027-03-03", "2027-03-25", "2027-04-12")),
            ("13 апреля откроется регистрация, 19 апреля — дедлайн. 20 апреля выступит Ватолин.",
             ("2026-04-13", "2026-04-19", "2026-04-20")),
            ("Регистрация открыта до 23:59 МСК 5 мая, старт курса 10 мая.",
             (None, "2026-05-05", "2026-05-10")),
            ("Хакатон 2026-12-10, deadline 2026-12-07",
             (None, "2026-12-07", "2026-12-10")),
            ("Регистрация с 20 декабря по 8 января 2027",
             ("2026-12-20", "2027-01-08", None)),
            ("Заявки с 01.05.26 по 20.05.26", ("2026-05-01", "2026-05-20", None)),
            ("Набор на курс по ML, который начнётся 12 февраля.", (None, None, "2026-02-12")),
            ("• Когда: 5–6 декабря\n• Регистрация: До 4 декабря на сайте",
             (None, "2026-12-04", "2026-12-05")),
            ("Приём заявок продлится с 15 по 30 марта. Даты проведения:\n2–3 апреля.",
             ("2026-03-15", "2026-03-30", "2026-04-02")),
            ("Регистрация откроется 01.02.2027, закроется 05.02.2027.",
             ("2027-02-01", "2027-02-05", None)),
            ("Срок подачи заявок с 5 по 9 мая. Проведение с 10 мая.",
             ("2026-05-05", "2026-05-09", "2026-05-10")),
        ]:
            with self.subTest(text=text):
                result = classify(text, TODAY)
                self.assertEqual(tuple(result[k] for k in (
                    "registration_start", "registration_end", "event_start")), expected)

    def test_do_not_guess(self):
        for text in ("В 2024 году. Регистрация открыта!",
                     "Курс. Заявки до 31 февраля 2027 года", "Архив 15 января 2024 года.",
                     "Регистрация с 25 мая по 2 мая", "Встреча в 19:00", "1.2.3.4"):
            with self.subTest(text=text):
                result = classify(text, TODAY)
                for key in ("registration_start", "registration_end", "event_start"):
                    self.assertIsNone(result[key])

    def test_new_year(self):
        result = classify("Заявки до 4 января", date(2026, 12, 21))
        self.assertEqual(result["registration_end"], "2027-01-04")

    def test_original_project_vocabulary(self):
        for phrase, kind, topic in [
            ("AI Hack", "Хакатон", "ИИ и ML"),
            ("ML Cup", "Соревнование", "ИИ и ML"),
            ("Школа 21 Сбера\nПрограммирование. Запись до 5 января", "Курс", "Программирование"),
            ("Вебинар о GigaChat", "Семинар", "NLP и LLM"),
            ("Стажировка по AQA", "Стажировка", "Тестирование"),
            ("Курс по Go", "Курс", "Программирование"),
            ("Лекция об ИИ\nРегистрация открыта\n#хакатон #ML", "Лекция", "ИИ и ML"),
        ]:
            with self.subTest(phrase=phrase):
                result = classify(phrase, TODAY)
                self.assertEqual(result["kind"], kind)
                self.assertIn(topic, result["topics"])
        self.assertFalse(classify("Бизнес-школа. Программа, разработанная совместно с вузом", TODAY)["topics"])

    def test_four_dates(self):
        published = date(2026, 12, 21)
        for text, expected in [
            ("Старт программы — 10 января 2027. Окончание курса 1 марта 2027. Запись до 31.12.2026",
             (None, "2026-12-31", "2027-01-10", "2027-03-01")),
            ("Хакатон по ML\nОнлайн. 29 января – 1 февраля 2027\nРегистрация команды",
             (None, None, "2027-01-29", "2027-02-01")),
            ("Хакатон 11–14 января, регистрация с 27 декабря по 8 января",
             ("2026-12-27", "2027-01-08", "2027-01-11", "2027-01-14")),
            ("До 10 декабря идёт набор. Стажировка с 15 декабря по 31 января 2027",
             (None, "2026-12-10", "2026-12-15", "2027-01-31")),
            ("Курс Python с 15 ноября по 8 февраля",
             (None, None, "2026-11-15", "2027-02-08")),
            ("28 февраля в 19:00 состоится лекция об ИИ", (None, None, "2027-02-28", None)),
            ("08.11.2026 23:59 Дедлайн регистрации\n09.11.2026 14:00 Старт первого тура\n"
             "16.11.2026 14:00 Дедлайн сдачи решений\n22.11.2026 Финал",
             (None, "2026-11-08", "2026-11-09", "2026-11-22")),
        ]:
            with self.subTest(text=text):
                result = classify(text, published)
                self.assertEqual(tuple(result[k] for k in (
                    "registration_start", "registration_end", "event_start", "event_end")), expected)

    def test_ambiguous_deadline(self):
        for text in ("Регистрация до 01.01.2027 и регистрация до 02.01.2027",
                     "Дедлайн сдачи решений — 30 декабря", "Опубликовано 15 декабря 2026"):
            self.assertIsNone(classify(text, TODAY)["registration_end"])

    def test_mentioned_dates(self):
        text = "5–7 МАЯ 2026, 31.02.2027, 3 июня, 2026-06-05, 2.7.26, 2.7.26"
        self.assertEqual(mentioned_dates(text, TODAY), {
            "2026-05-05", "2026-05-07", "2026-06-03", "2026-06-05", "2026-07-02",
        })
        self.assertEqual(mentioned_dates("с 30 декабря по 2 января 2027", TODAY),
                         {"2026-12-30", "2027-01-02"})
