"""Download and identify individual and combined Codeforces statements."""

from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
import re
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from urllib.request import urlopen

from bs4 import BeautifulSoup, Tag


HOSTS = {"codeforces.com", "www.codeforces.com"}
CONTEST_PATH = r"(?:/(?:contest|gym)/[0-9]+|/group/[A-Za-z0-9]+/contest/[0-9]+)"
PROBLEM_PATH = (
    rf"(?P<root>{CONTEST_PATH}/problem|/problemset/problem/[0-9]+"
    r"|/problemsets/acmsguru/problem/[0-9]+)/(?P<index>[A-Za-z0-9]+)"
)
LOCALE_NAMES = {
    "en": ("Codeforces Problem Collection", "Codeforces Problemset"),
    "ru": ("Сборник задач Codeforces", "Задачи Codeforces"),
}


@dataclass(frozen=True)
class Statement:
    title: str
    code: str
    url: str
    base_url: str
    locale: str
    markup: Tag


@dataclass(frozen=True)
class Packet:
    title: str
    filename: str
    statements: list[Statement]
    locale: str
    contest: bool = False


def codeforces_url(value, pattern, locale):
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc.lower() not in HOSTS:
        raise ValueError(f"expected a Codeforces HTTPS URL, got {value!r}")
    path = parts.path.rstrip("/")
    match = re.fullmatch(pattern, path)
    if not match:
        raise ValueError(f"unsupported Codeforces URL: {value}")
    locale = locale or parse_qs(parts.query).get("locale", ["en"])[0]
    if locale not in LOCALE_NAMES:
        raise ValueError("language must be en or ru")
    return urlunsplit(("https", parts.netloc, path, urlencode({"locale": locale}), "")), match, locale


def read_page(url, saved=None):
    if saved is not None:
        return BeautifulSoup(saved.read_bytes(), "html.parser"), url
    try:
        with urlopen(url, timeout=20) as response:
            return BeautifulSoup(response.read(), "html.parser"), response.url
    except (URLError, HTTPException, TimeoutError) as error:
        raise ValueError(f"could not download {url} ({error}). Open the page in a browser and use --html.") from error


def statement_from_tag(tag, code, url, base_url, locale):
    heading = tag.select_one(".header .title")
    title = heading.get_text(" ", strip=True) if heading else ""
    if not title:
        raise ValueError(f"statement heading is missing for {code}")
    return Statement(title, code, url, base_url, locale, tag)


def load_problem(value, language, saved: Path | None):
    shorthand = re.fullmatch(r"([0-9]+)([A-Za-z][A-Za-z0-9]*)", value)
    if shorthand:
        contest_id, index = shorthand.groups()
        value = f"https://codeforces.com/problemset/problem/{contest_id}/{index.upper()}"
    url, match, locale = codeforces_url(value, PROBLEM_PATH, language)
    root = match["root"]
    contest_id = re.search(r"/([0-9]+)(?:/problem)?$", root)[1]
    prefix = "gym-" if root.startswith("/gym/") else "acmsguru-" if "/acmsguru/" in root else ""
    code = prefix + contest_id + match["index"].upper()
    page, base = read_page(url, saved)
    statements = page.select(".problem-statement")
    if len(statements) != 1:
        raise ValueError(f"expected one statement for {code}, found {len(statements)}. Check the URL or saved HTML.")
    return statement_from_tag(statements[0], code, url, base, locale)


def load_group(values, locale, saved):
    paths = saved or [None] * len(values)
    statements = [load_problem(value, locale, path) for value, path in zip(values, paths, strict=True)]
    locale = locale or statements[0].locale
    if len(statements) == 1:
        return Packet(statements[0].title, statements[0].code, statements, locale)
    return Packet(LOCALE_NAMES[locale][0], "problems", statements, locale)


def load_contest(value, language, saved: Path | None):
    if re.fullmatch(r"[0-9]+", value):
        value = f"https://codeforces.com/contest/{value}"
    _, match, locale = codeforces_url(value, rf"(?P<root>{CONTEST_PATH})(?:/problems)?", language)
    parts = urlsplit(value)
    root = match["root"]
    contest_id = root.rsplit("/", 1)[1]
    filename = ("gym-" if root.startswith("/gym/") else "contest-") + contest_id
    public_root = f"https://{parts.netloc}{root}"
    combined_url = f"{public_root}/problems?locale={locale}"
    page, base = read_page(combined_url, saved)
    tags = page.select(".problem-statement")
    if not tags:
        raise ValueError("no statements found on the Complete problemset page. Check contest access or use --html.")

    statements = []
    seen = set()
    for tag in tags:
        heading = tag.select_one(".header .title")
        title = heading.get_text(" ", strip=True) if heading else ""
        index_match = re.match(r"^([A-Z][A-Z0-9]*|[0-9]+)\s*\.", title)
        if not index_match or index_match[1] in seen:
            raise ValueError(f"could not identify a unique contest problem from heading {title!r}")
        index = index_match[1]
        seen.add(index)
        code = ("gym-" if root.startswith("/gym/") else "") + contest_id + index
        url = f"{public_root}/problem/{index}?locale={locale}"
        statements.append(statement_from_tag(tag, code, url, base, locale))

    contest_title = page.select_one(".contest-name, .contest-title")
    title = contest_title.get_text(" ", strip=True) if contest_title else ""
    if not title and page.title:
        title = re.sub(r"^Problems\s*[-–]\s*|\s*[-–]\s*Codeforces\s*$", "", page.title.get_text(strip=True))
        if title in {"Problems", "Codeforces", "Задачи"}:
            title = ""
    title = title or f"{LOCALE_NAMES[locale][1]} {contest_id}"
    return Packet(title, filename, statements, locale, contest=True)
