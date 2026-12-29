"""Synthetic examples to exercise the UI without network access."""
from datetime import timedelta

from agents import scout
from feeds import Post


def demo_data(now, sources):
    def day(delta):
        return (now + timedelta(days=delta)).strftime("%d.%m.%Y")

    examples = [
        ("Хакатон по компьютерному зрению", "Командная задача по сегментации изображений и обработке видео.", -3, 2, 6),
        ("Открытая лекция о сжатии видео", "Демонстрационная карточка с упоминанием Дмитрия Ватолина.", None, 4, 5),
        ("Кейс-чемпионат по продуктовой аналитике", "Анализ данных и проверка гипотез с помощью SQL.", 1, 7, 12),
        ("Мини-курс по глубокому обучению", "Пример упоминания Антона Конушина. Нейронные сети для 3D Vision.", 3, 10, 14),
        ("Стажировка по DevOps", "Linux, Kubernetes и мониторинг распределённых систем.", -2, 11, None),
        ("Грант на исследования в области ML", "Пример с упоминанием Ивана Оселедца. Тензорные методы и оптимизация.", 2, 20, None),
        ("Зимняя школа анализа данных", "Архивный пример программы по Data Science.", -30, -12, -6),
    ]
    events = []
    for i, (title, body, start, end, event) in enumerate(examples):
        dates = "Регистрация " + ("с " + day(start) + " " if start is not None else "") + "до " + day(end)
        if event is not None:
            dates += "\nДата проведения " + day(event)
        text = f"{title}\n{body}\n{dates}"
        post = Post("https://example.org/", text, (now - timedelta(hours=i)).isoformat())
        card = scout({"name": "Демо", "tech": True}, post, now.date())
        card["summary"] = body
        events.append(card)
    return dict(demo=True, updated_at=now.isoformat(), events=events,
                sources=[dict(name=s["name"], url=s["url"], status="Демо · без сети", count=0) for s in sources])
