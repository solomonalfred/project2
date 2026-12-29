"""Read public feeds. Only the configured source URLs are fetched."""
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import quote, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen


@dataclass
class Post:
    url: str
    text: str
    published_at: str | None = None
    kind: str | None = None
    # Keep a stable record key even when several cards point to the same original.
    original_url: str | None = None
    event_status: str | None = None
    registration_closed: bool = False


class Unavailable(Exception):
    """Short message safe to display in the public dashboard."""


def download(url, data=None):
    req = Request(url, data=data, headers={"User-Agent": "EventBot/1.0 (public event index)"})
    with urlopen(req, timeout=25) as response:
        body = response.read(5_000_001)
        if len(body) > 5_000_000:
            raise Unavailable("Слишком большая страница")
        return body.decode(response.headers.get_content_charset() or "utf-8", errors="replace")


class Telegram(HTMLParser):
    def __init__(self, channel):
        super().__init__()
        self.channel = channel
        self.posts = []
        self.post = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "div":
            post = values.get("data-post", "")
            if post:
                self.post = None
                self.depth = 0
            if re.fullmatch(re.escape(self.channel) + r"/[0-9]+", post, re.I):
                self.post = Post("https://t.me/" + post, "")
                self.posts.append(self.post)
                self.depth = 0
            elif self.depth or "tgme_widget_message_text" in values.get("class", "").split():
                self.depth += 1
        if self.post and tag == "time" and values.get("datetime"):
            self.post.published_at = values["datetime"]
        if self.depth and tag == "br":
            self.handle_data("\n")

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.post and self.depth:
            self.post.text += data


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    ignored = {"script", "style", "nav", "footer", "noscript", "svg", "head"}

    def handle_starttag(self, tag, attrs):
        if tag in self.ignored:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.ignored and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def page_posts(source, html):
    parser = VisibleText()
    parser.feed(html)
    text = " ".join(" ".join(parser.parts).split())
    if len(text) < 80 or re.search("captcha|проверка браузера|access denied", text[:180], re.I):
        raise Unavailable("Нет содержимого страницы")
    url = source["url"]
    if source["page"] == "grants":
        from bs4 import BeautifulSoup
        entries = []
        for row in BeautifulSoup(html, "html.parser").select(".classification-parent-row.contest-table-row"):
            number = row.select_one(".contest-num")
            name = row.select_one(".contest-name")
            end = row.select_one(".contest-date")
            if not (number and name and end):
                continue
            deadline = re.search(r"до\s+(\d\d\.\d\d\.20\d\d)", end.get_text(" ", strip=True))
            if deadline:
                announcement = next((a for a in row.select("a[href]") if "Извещение" in a.get_text()), None)
                link = urljoin(url, announcement["href"]) if announcement else url
                if urlsplit(link)[:2] != urlsplit(url)[:2]:
                    link = url
                entries.append((number.get_text(strip=True), name.get_text(" ", strip=True), deadline[1], link))
        if not entries:
            entries = [(*fields, url) for fields in re.findall(r"\b(\d{3,6})\s+(Конкурс.{8,900}?)\s+до\s+(\d\d\.\d\d\.20\d\d)", text, re.I)]
        return [Post(f"{url}#grant-{number}", f"РНФ №{number} · {name}\nПриём заявок до {deadline}", original_url=link)
                for number, name, deadline, link in entries]
    return [Post(url, text)]


def vk_widget(group_id):
    """VK's public community widget renders the most recent posts as HTML."""
    from bs4 import BeautifulSoup
    import requests

    group_id = int(group_id)
    params = {"gid": group_id, "mode": 2, "width": 600, "height": 1000, "wide": 1}
    for domain in ("vk.ru", "vk.com"):
        try:
            response = requests.get(f"https://{domain}/widget_community.php", params=params, timeout=16)
            response.raise_for_status()
        except requests.RequestException:
            continue
        page = BeautifulSoup(response.content, "html.parser")
        posts = []
        for card in page.select("div.post[data-post-id]"):
            post_id = card["data-post-id"]
            if not re.fullmatch(rf"-{group_id}_\d+", post_id):
                continue
            body = card.select_one(".wall_post_text")
            stamp = card.select_one(".rel_date[data-date]")
            if not stamp or not stamp["data-date"].isdigit():
                continue
            for br in body.select("br") if body else []:
                br.replace_with("\n")
            text = body.get_text().strip().replace("\xa0", " ") if body else ""
            published = datetime.fromtimestamp(int(stamp["data-date"]), timezone.utc)
            posts.append(Post("https://vk.ru/wall" + post_id, text, published.isoformat()))
        if posts:
            return posts
    raise Unavailable("Виджет VK не вернул публикаций")


def vk(domain):
    token = os.environ.get("VK_TOKEN")
    if not token:
        raise Unavailable("Нет VK_TOKEN")
    form = urlencode(dict(domain=domain, count=50, v="5.199", access_token=token))
    result = json.loads(download("https://api.vk.com/method/wall.get", form.encode()))
    if "error" in result:
        raise Unavailable(f"Ошибка VK {int(result['error']['error_code'])}")
    return [Post(f"https://vk.ru/wall{int(item['owner_id'])}_{int(item['id'])}",
                 item.get("text", ""), datetime.fromtimestamp(item["date"], timezone.utc).isoformat())
            for item in result["response"]["items"]]


def split_digest(post):
    """Numbered round-ups use one Telegram link for several independent events."""
    parts = re.split(r"(?m)^[ \t]*\d\ufe0f?\u20e3", post.text)
    if len(parts) < 3:
        return [post]
    return [Post(f"{post.url}#item-{index}", part.strip(), post.published_at, original_url=post.url)
            for index, part in enumerate(parts[1:], 1) if part.strip()]


def fetch(source):
    url = urlsplit(source["url"])
    channel = url.path.strip("/")
    if url.hostname == "t.me":
        parser = Telegram(channel)
        parser.feed(download("https://t.me/s/" + channel))
        posts = parser.posts
        if channel.lower() == "postypashki_old":
            posts = [part for post in posts for part in split_digest(post)]
    elif source.get("page") in ("ods", "changellenge"):
        from catalogs import catalog_posts
        posts = catalog_posts(source)
    elif source.get("page") == "grants":
        import requests
        response = requests.get(source["url"], timeout=22)
        response.raise_for_status()
        posts = page_posts(source, response.content.decode("utf-8", errors="replace"))
    elif url.hostname == "vk.ru":
        if not source.get("group_id"):
            posts = vk(channel)
        elif not os.getenv("VK_TOKEN"):
            posts = vk_widget(source["group_id"])
        else:
            try:
                posts = vk(channel)
            except (Unavailable, OSError, ValueError, KeyError):
                posts = []
            if not posts:
                posts = vk_widget(source["group_id"])
    else:
        posts = page_posts(source, download(quote(source["url"], safe=":/?=&%")))
    # A post may be just a photo or video. Link to it without making up a description.
    for post in posts:
        if not post.text.strip() and post.published_at:
            post.kind = "Медиа"
    posts = [p for p in posts if p.text.strip() or p.kind == "Медиа"]
    if not posts:
        raise Unavailable("Нет доступных публикаций")
    return posts
