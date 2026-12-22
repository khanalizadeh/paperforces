"""Prepare print HTML and render it through Chromium."""

import base64
from html import escape
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit

from bleach import clean
from bs4 import BeautifulSoup
from latex2mathml.converter import convert
from playwright.sync_api import sync_playwright

from statements import Packet, Statement


ROOT = Path(__file__).resolve().parent
FORMULA = re.compile(r"\$\$\$(.+?)\$\$\$|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)
ALLOWED_TAGS = """
    a b blockquote br caption center code col colgroup dd del div dl dt em figure
    figcaption h1 h2 h3 h4 h5 h6 hr i img li ol p pre s samp small span strong sub
    sup table tbody td th thead tfoot tr tt u ul var wbr
""".split()
ATTRIBUTES = {
    "*": ["class", "dir", "id", "lang", "title"],
    "a": ["href"],
    "img": ["alt", "src", "width", "height"],
    "td": ["colspan", "rowspan"],
    "th": ["colspan", "rowspan", "scope"],
    "col": ["span"],
    "colgroup": ["span"],
    "ol": ["start"],
    "li": ["value"],
}
LABELS = {
    "en": ("Contents", "Source", "Contest problemset", "Problem collection"),
    "ru": ("Содержание", "Источник", "Задачи соревнования", "Сборник задач"),
}


def web_url(value, base_url):
    try:
        url = urljoin(base_url, value)
        if urlsplit(url).scheme in {"http", "https"}:
            return url
    except ValueError:
        pass
    return ""


def typeset_formulas(page, code):
    for node in page.find_all(string=True):
        if node.find_parent(["code", "pre"]) or not FORMULA.search(node):
            continue
        parts = []
        end = 0
        for match in FORMULA.finditer(node):
            parts.append(escape(node[end:match.start()]))
            tex = next(group for group in match.groups() if group is not None)
            display = match[3] is not None
            try:
                math = convert(tex, display="block" if display else "inline")
                # Math content from the statement should never add PDF link annotations.
                math = re.sub(r'\s(?:xlink:)?href="[^"]*"', "", math)
            except Exception:
                print(f"paperforces: {code}: keeping unrendered TeX {tex!r}", file=sys.stderr)
                math = f"<code>{escape(tex)}</code>"
            parts.append(f'<span class="equation">{math}</span>' if display else math)
            end = match.end()
        parts.append(escape(node[end:]))
        node.replace_with(*list(BeautifulSoup("".join(parts), "html.parser").contents))


def statement_html(problem: Statement, number: int):
    # Work on a copy so a statement can be rendered again with another layout.
    page = BeautifulSoup(str(problem.markup), "html.parser")
    for script in page.select('script[type^="math/tex"]'):
        left, right = (r"\[", r"\]") if "mode=display" in script.get("type", "") else ("$$$", "$$$")
        script.replace_with(left + script.get_text() + right)
    for element in page.select(
        "script, style, iframe, object, embed, button, noscript, template, "
        ".input-output-copier, .MathJax, .MathJax_Display, .MathJax_Preview, "
        ".MathJax_SVG, .MathJax_SVG_Display, .MJX_Assistive_MathML"
    ):
        element.decompose()

    heading = page.select_one(".header .title")
    heading.name = "h1"
    for section in page.select(".section-title"):
        section.name = "h2"
    for item in page.find_all(id=True):
        item["id"] = f"p{number}-{item['id']}"
    for link in page.select("a[href]"):
        href = link["href"]
        link["href"] = f"#p{number}-{href[1:]}" if href.startswith("#") else web_url(href, problem.base_url)
    for image in page.find_all("img"):
        src = image.get("src", "").strip()
        if not re.match(r"^data:image/(?:png|jpe?g|gif|webp|svg\+xml)[;,]", src, re.I):
            src = web_url(src, problem.base_url) if src else ""
        image["src"] = src

    markup = clean(str(page), tags=ALLOWED_TAGS, attributes=ATTRIBUTES,
                   protocols={"http", "https", "data"}, strip=True)
    page = BeautifulSoup(markup, "html.parser")
    typeset_formulas(page, problem.code)
    source_label = LABELS[problem.locale][1]
    source = urlsplit(problem.url)
    printed_url = escape(source.netloc + source.path)
    return (
        f'<article id="problem-{number}" lang="{problem.locale}">'
        f'{page}<p class="source">{source_label} · '
        f'<a href="{escape(problem.url)}">{printed_url}</a></p></article>'
    )


def font_styles():
    faces = [
        ("Latin Modern", "lmroman10-regular", "normal", "normal"),
        ("Latin Modern", "lmroman10-bold", "bold", "normal"),
        ("Latin Modern", "lmroman10-italic", "normal", "italic"),
        ("Latin Modern Mono", "lmmono10-regular", "normal", "normal"),
    ]
    rules = []
    for family, filename, weight, style in faces:
        data = (ROOT / "fonts" / f"{filename}.otf").read_bytes()
        encoded = base64.b64encode(data).decode("ascii")
        rules.append(
            f"@font-face {{ font-family: '{family}'; font-weight: {weight}; font-style: {style}; "
            f"src: url(data:font/otf;base64,{encoded}) format('opentype'); }}"
        )
    return "\n".join(rules)


def packet_html(packet: Packet):
    title = escape(packet.title)
    contents, _, contest_label, collection_label = LABELS[packet.locale]
    front = ""
    if packet.contest or len(packet.statements) > 1:
        links = "".join(
            f'<li><a href="#problem-{number}"><span>{escape(problem.title)}</span>'
            f'<small>{escape(problem.code)}</small></a></li>'
            for number, problem in enumerate(packet.statements, 1)
        )
        front = (
            f'<section class="front"><p class="edition">{contest_label if packet.contest else collection_label}</p>'
            f'<h1>{title}</h1><h2>{contents}</h2><ol class="contents">{links}</ol></section>'
        )
    articles = "".join(statement_html(problem, number) for number, problem in enumerate(packet.statements, 1))
    styles = font_styles() + (ROOT / "print.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="{packet.locale}">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; img-src https: http: data:; font-src data:; style-src 'unsafe-inline'">
<title>{title}</title><style>{styles}</style>
<main>{front}{articles}</main>
</html>"""


def render_pdf(packet: Packet, paper: str, channel: str | None):
    document = packet_html(packet)
    label = escape(packet.filename if len(packet.statements) == 1 and not packet.contest else packet.title)
    footer = f"""
    <div style="width:100%;margin:0 20mm 3mm;padding-top:1.6mm;border-top:0.6px solid #aeb8b3;
                display:flex;justify-content:space-between;font:9pt Georgia,serif;color:#3e5550">
      <span style="max-width:85%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{label}</span>
      <span style="white-space:nowrap"><span class="pageNumber"></span> / <span class="totalPages"></span></span>
    </div>
    """
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=channel, timeout=20000)
        try:
            page = browser.new_page()
            page.set_content(document, wait_until="domcontentloaded")
            broken = page.evaluate("""
                async () => {
                    await document.fonts.ready;
                    const images = [...document.images];
                    await Promise.race([
                        Promise.allSettled(images.map(image => image.decode())),
                        new Promise(resolve => setTimeout(resolve, 15000))
                    ]);
                    return images.filter(image => !image.complete || !image.naturalWidth)
                        .map(image => image.alt || image.getAttribute('src')?.slice(0, 180) || 'unnamed image');
                }
            """)
            if broken:
                raise ValueError(f"could not load statement images: {', '.join(broken)}")
            return page.pdf(
                format="A4" if paper == "a4" else "Letter",
                margin={"top": "17mm", "right": "20mm", "bottom": "20mm", "left": "20mm"},
                print_background=True, display_header_footer=True, header_template="<span></span>",
                footer_template=footer, tagged=True, outline=True,
            )
        finally:
            browser.close()
