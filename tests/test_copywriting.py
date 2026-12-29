import unittest

from copywriting import fallback_action, fallback_title
from rules import KINDS


class CopywritingTests(unittest.TestCase):
    def test_strip_noise(self):
        title = fallback_title(
            "#МГУ   🚀\nВсем привет!\n🎓 Лекция «Глубокое обучение» #ml https://t.me/xyz\nПодробности ниже",
            "Лекция", "МГУ")
        self.assertEqual(title, "Лекция «Глубокое обучение»")
        self.assertEqual(fallback_title("1️⃣ C# и C++ #программирование", "Курс", "ODS"), "C# и C++")
        self.assertEqual(fallback_title("Reading Group #7", "Семинар", "DLS"), "Reading Group #7")

    def test_title_length_and_empty_content(self):
        title = fallback_title("Хакатон по ML " + "для студентов " * 20, "Хакатон", "МГУ")
        self.assertLessEqual(len(title), 110)
        self.assertTrue(title.endswith("…"))
        self.assertEqual(fallback_title("💡\nhttps://t.me/xyz", "Курс", "МГУ"), "Курс · МГУ")
        self.assertEqual(fallback_title("Навигация", "Обновление сайта", "Поступашки"), "Поступашки")

    def test_actions(self):
        for kind in (*KINDS, "Публикация", "Упоминание", "Обновление сайта"):
            with self.subTest(kind=kind):
                action = fallback_action("Текст", kind, [])
                self.assertNotEqual(action, fallback_action("Текст", "другой", []))
                self.assertLess(len(action), 155)
                self.assertNotIn("http", action)
        self.assertIn("прошёл", fallback_action("Хакатон", "Хакатон", [], "2000-12-01"))
        self.assertIn("отклик", fallback_action("Стажировка", "Стажировка", [], "2999-12-01"))
        self.assertIn("посмотреть запись", fallback_action("Запись лекции", "Лекция", []))
        self.assertIn("регистрация", fallback_action("Запись на лекцию", "Лекция", []))
        self.assertNotIn("участ", fallback_action("Интервью", "", ["Иван Оселедец"]))
