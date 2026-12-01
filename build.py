import json
import pathlib
import html
import datetime
import re

from urllib.parse import urlsplit, quote
from xml.sax.saxutils import escape

# =====================================
# CONFIGURATION
# =====================================

P = pathlib.Path(__file__).resolve().parent

C = json.loads(
    (P / "config.json").read_text(
        encoding="utf-8"
    )
)

O = P / "public"
O.mkdir(parents=True, exist_ok=True)

NAME = C.get("name", "Trend Khabar 24")

BASE = str(
    C.get("site_url", "")
).rstrip("/")

if not BASE:
    BASE = "https://kama9853.github.io/trend-khabar24"

E = lambda s: html.escape(str(s), quote=True)

A = []

# =====================================
# LOAD ARTICLES
# =====================================

for file in (P / "content").glob("*.json"):
    try:
        a = json.loads(
            file.read_text(encoding="utf-8")
        )

        slug = str(a.get("slug", ""))

        if (
            a.get("published") is True
            and re.fullmatch(r"[a-zA-Z0-9_-]+", slug)
        ):
            A.append(a)

    except Exception as error:
        print("Skipped:", file.name, str(error))

A.sort(
    key=lambda a: str(a.get("date", "")),
    reverse=True
)

# =====================================
# HELPER FUNCTIONS
# =====================================

def write(path, content):

    target = O / path

    target.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    target.write_text(
        content,
        encoding="utf-8"
    )


def safe_url(url):

    try:
        parsed = urlsplit(str(url))

        return (
            parsed.scheme in ("https", "http")
            and bool(parsed.netloc)
        )

    except ValueError:
        return False


def image_path(a):

    if not isinstance(a, dict):
        return ""

    image = a.get("image", {})

    if not isinstance(image, dict):
        return ""

    path = str(image.get("path", ""))

    if not path.startswith("images/"):
        return ""

    target = (O / path).resolve()

    if not target.is_relative_to(O.resolve()):
        return ""

    if not target.is_file():
        return ""

    if target.suffix.lower() not in (
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".svg"
    ):
        return ""

    return quote(path, safe="/")


def real_image(a):

    if not isinstance(a, dict):
        return ""

    image = a.get("image", {})

    if not isinstance(image, dict):
        return ""

    if image.get("fallback"):
        return ""

    return image_path(a)


def image_html(a, article=False):

    path = image_path(a)

    if not path:
        return """
<div class="cover">
TREND&nbsp;<b>KHABAR 24</b>
</div>
"""

    image = a.get("image", {})

    alt = E(
        image.get("alt")
        or a.get("title", "")
    )

    loading = "eager" if article else "lazy"

    priority = (
        'fetchpriority="high"'
        if article else ""
    )

    return f"""
<img
class="news-image"
src="{E(path)}"
alt="{alt}"
loading="{loading}"
{priority}
decoding="async">
"""


def image_credit(a):

    if not real_image(a):
        return ""

    image = a.get("image", {})

    author = E(
        image.get("author") or ""
    )

    license_name = E(
        image.get("license") or ""
    )

    source = image.get("source", "")

    license_url = image.get(
        "license_url", ""
    )

    parts = ["संदर्भ चित्र"]

    if author:
        parts.append(author)

    if license_name:

        if safe_url(license_url):

            parts.append(
                f'<a href="{E(license_url)}" '
                'target="_blank" '
                'rel="noopener noreferrer">'
                f'{license_name}</a>'
            )

        else:
            parts.append(license_name)

    if safe_url(source):

        parts.append(
            f'<a href="{E(source)}" '
            'target="_blank" '
            'rel="noopener noreferrer">'
            'मूल फोटो</a>'
        )

    return (
        '<div class="image-credit">'
        + " | ".join(parts)
        + "</div>"
    )


# =====================================
# WEBSITE DESIGN
# =====================================

CSS = """
* {
    box-sizing: border-box;
}

body {
    margin: 0;
    background: #f1f4f8;
    color: #172033;
    font-family: system-ui, sans-serif;
    line-height: 1.7;
}

a {
    color: inherit;
    text-decoration: none;
}

header {
    background: #101c32;
    color: white;
    padding: 24px 16px;
    text-align: center;
}

.logo {
    font-size: clamp(26px, 6vw, 40px);
    font-weight: 900;
    letter-spacing: -1px;
}

.logo b {
    color: #ff5147;
}

header small {
    display: block;
    color: #d5ddeb;
    font-size: 14px;
}

nav {
    background: #192b49;
    padding: 14px;
    display: flex;
    gap: 24px;
    overflow-x: auto;
    white-space: nowrap;
    color: white;
    justify-content: center;
}

nav a:hover {
    color: #ff6659;
}

.breaking {
    background: white;
    display: flex;
    align-items: center;
    border-bottom: 1px solid #ddd;
    overflow: hidden;
}

.breaking strong {
    background: #d71920;
    color: white;
    padding: 12px;
    white-space: nowrap;
}

.breaking span {
    padding: 10px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

main {
    max-width: 1200px;
    margin: auto;
    padding: 24px 16px;
    min-height: 65vh;
}

.section-title {
    border-left: 5px solid #d71920;
    padding-left: 12px;
    font-size: 27px;
    margin-bottom: 24px;
}

.grid {
    display: grid;
    grid-template-columns:
        repeat(auto-fit, minmax(280px, 1fr));
    gap: 20px;
}

.card {
    background: white;
    border-radius: 14px;
    overflow: hidden;
    box-shadow: 0 4px 18px #0000000d;
    border: 1px solid #e4e8ef;
    transition: transform .2s;
}

.card:hover {
    transform: translateY(-3px);
}

.cover {
    width: 100%;
    aspect-ratio: 16 / 9;
    background: linear-gradient(
        135deg, #101c32, #304d78
    );
    color: white;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 25px;
    font-weight: 900;
    text-align: center;
    padding: 20px;
}

.cover b {
    color: #ff6659;
}

.news-image {
    display: block;
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
    background: #101c32;
}

.image-credit {
    padding: 7px 12px;
    color: #64748b;
    font-size: 11px;
    line-height: 1.5;
    overflow-wrap: anywhere;
}

.image-credit a {
    color: #174e90;
    text-decoration: underline;
}

.card-body {
    padding: 20px;
}

.tag {
    display: inline-block;
    background: #fff0ef;
    color: #c71920;
    font-weight: 700;
    font-size: 13px;
    padding: 4px 12px;
    border-radius: 5px;
}

.card h2 {
    font-size: 21px;
    line-height: 1.5;
    margin: 12px 0;
}

.card h2 a:hover {
    color: #d71920;
}

.card p {
    color: #536174;
    font-size: 15px;
}

.date {
    color: #64748b;
    font-size: 13px;
}

.read-more {
    display: inline-block;
    color: #d71920;
    font-weight: 700;
    margin-top: 12px;
}

article {
    max-width: 850px;
    margin: auto;
    background: white;
    padding: 30px;
    border-radius: 14px;
    box-shadow: 0 4px 18px #0000000d;
}

article h1 {
    font-size: clamp(25px, 5vw, 38px);
    line-height: 1.4;
}

article p {
    font-size: 18px;
    line-height: 1.9;
}

article a {
    color: #174e90;
    overflow-wrap: anywhere;
}

article img {
    width: 100%;
    border-radius: 10px;
}

article .news-image {
    margin-top: 18px;
    height: auto;
    aspect-ratio: auto;
    object-fit: contain;
    background: transparent;
}

article .cover {
    margin-top: 18px;
    border-radius: 10px;
}

.notice {
    background: #edf4ff;
    border-left: 4px solid #285ca8;
    padding: 14px;
    margin: 20px 0;
    font-size: 14px;
}

footer {
    background: #101c32;
    color: #d5ddeb;
    padding: 30px 16px;
    text-align: center;
}

footer a {
    display: inline-block;
    margin: 6px 10px;
    color: white;
}

@media(max-width: 600px) {

    nav {
        justify-content: flex-start;
    }

    .grid {
        grid-template-columns: 1fr;
    }

    article {
        padding: 20px;
    }

    main {
        padding: 18px 12px;
    }

    .card h2 {
        font-size: 20px;
    }
}
"""

write("style.css", CSS)

# =====================================
# HTML TEMPLATE AND SEO
# =====================================

def page(
    title,
    body,
    desc="",
    path="/",
    article=None
):

    canonical = BASE + path

    schema = ""
    og_image = ""
    twitter_image = ""

    photo = real_image(article)

    if photo:

        photo_url = BASE + "/" + photo

        og_image = (
            f'<meta property="og:image" '
            f'content="{E(photo_url)}">'
        )

        twitter_image = (
            f'<meta name="twitter:image" '
            f'content="{E(photo_url)}">'
        )

    else:
        photo_url = ""

    twitter_card = (
        "summary_large_image"
        if photo_url else "summary"
    )

    if article:

        data = {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "headline": title,
            "description": desc,
            "datePublished": article.get("date", ""),
            "mainEntityOfPage": canonical,
            "inLanguage": "hi",
            "articleSection": article.get(
                "category", "खबरें"
            ),
            "author": {
                "@type": "Organization",
                "name": NAME,
                "url": BASE + "/"
            },
            "publisher": {
                "@type": "Organization",
                "name": NAME
            }
        }

        if article.get("updated"):
            data["dateModified"] = article["updated"]

        if photo_url:
            data["image"] = [photo_url]

        raw = json.dumps(
            data,
            ensure_ascii=False
        ).replace("<", "\\u003c")

        schema = (
            '<script type="application/ld+json">'
            + raw
            + '</script>'
        )

    latest = (
        A[0].get("title", "")
        if A else "नई खबरें जल्द उपलब्ध होंगी"
    )

    year = datetime.date.today().year

    og_type = "article" if article else "website"

    return f"""<!DOCTYPE html>
<html lang="hi">

<head>

<meta charset="UTF-8">

<meta name="viewport"
content="width=device-width, initial-scale=1">

<title>{E(title)} | {E(NAME)}</title>

<meta name="description"
content="{E(desc)}">

<meta name="robots"
content="index, follow, max-image-preview:large">

<meta name="theme-color"
content="#101c32">

<link rel="canonical"
href="{E(canonical)}">

<link rel="stylesheet"
href="style.css">

<link rel="alternate"
type="application/rss+xml"
title="{E(NAME)}"
href="rss.xml">

<meta property="og:title"
content="{E(title)}">

<meta property="og:description"
content="{E(desc)}">

<meta property="og:url"
content="{E(canonical)}">

<meta property="og:site_name"
content="{E(NAME)}">

<meta property="og:locale"
content="hi_IN">

<meta property="og:type"
content="{og_type}">

{og_image}

<meta name="twitter:card"
content="{twitter_card}">

<meta name="twitter:title"
content="{E(title)}">

<meta name="twitter:description"
content="{E(desc)}">

{twitter_image}

{schema}

</head>

<body>

<header>

<a class="logo" href="./">
TREND <b>KHABAR 24</b>
</a>

<small>भारत की ट्रेंडिंग खबरें</small>

</header>

<nav>

<a href="./">होम</a>

<a href="categories.html">कैटेगरी</a>

<a href="about.html">हमारे बारे में</a>

<a href="editorial.html">संपादकीय नीति</a>

<a href="contact.html">संपर्क</a>

</nav>

<div class="breaking">

<strong>ताजा खबर</strong>

<span>{E(latest)}</span>

</div>

<main>

{body}

</main>

<footer>

<strong>TREND KHABAR 24</strong>

<p>
भारत की ट्रेंडिंग खबरें और उपयोगी जानकारी
</p>

<a href="about.html">हमारे बारे में</a>

<a href="privacy.html">गोपनीयता</a>

<a href="editorial.html">संपादकीय नीति</a>

<a href="contact.html">संपर्क</a>

<a href="terms.html">शर्तें</a>

<a href="rss.xml">RSS</a>

<p>© {year} {E(NAME)}</p>

</footer>

</body>

</html>
"""


# =====================================
# ARTICLE CARDS
# =====================================

def card(a):

    slug = E(a["slug"])

    title = E(a.get("title", ""))

    desc = E(a.get("description", ""))

    category = E(
        a.get("category", "खबरें")
    )

    date = E(a.get("date", ""))

    return f"""
<div class="card">

<a href="{slug}.html">

{image_html(a)}

</a>

{image_credit(a)}

<div class="card-body">

<span class="tag">{category}</span>

<h2>

<a href="{slug}.html">{title}</a>

</h2>

<p>{desc}</p>

<div class="date">{date}</div>

<a class="read-more"
href="{slug}.html">

पूरी खबर पढ़ें →

</a>

</div>

</div>
"""


# =====================================
# GENERATE ARTICLE PAGES
# =====================================

cards = []

categories = {}

paths = ["/"]

real_count = 0

fallback_count = 0

for a in A:

    slug = str(a["slug"])

    title = a.get("title", "")

    desc = a.get("description", "")

    category = a.get("category", "खबरें")

    date = a.get("date", "")

    path = "/" + slug + ".html"

    paragraphs = "".join(
        "<p>" + E(p) + "</p>"
        for p in a.get("paragraphs", [])
    )

    sources = ""

    for s in a.get("sources", []):

        if not isinstance(s, dict):
            continue

        url = s.get("url", "")

        if safe_url(url):

            sources += (
                '<p><a target="_blank" '
                'rel="noopener noreferrer" '
                f'href="{E(url)}">'
                f'{E(s.get("title", "स्रोत"))}'
                '</a></p>'
            )

    if not sources:

        sources = (
            "<p>स्रोत उपलब्ध नहीं हैं।</p>"
        )

    related = [
        item for item in A
        if item["slug"] != slug
        and item.get("category") == category
    ][:3]

    related_html = ""

    if related:

        related_html = (
            '<h2 class="section-title">'
            'संबंधित खबरें</h2>'
            '<div class="grid">'
            + "".join(card(item) for item in related)
            + "</div>"
        )

    body = f"""
<article>

<span class="tag">{E(category)}</span>

<h1>{E(title)}</h1>

<div class="date">

प्रकाशित: {E(date)}

</div>

{image_html(a, article=True)}

{image_credit(a)}

<div class="notice">

यह AI-सहायता प्राप्त लेख है।
महत्वपूर्ण जानकारी के लिए मूल स्रोत देखें।

</div>

{paragraphs}

<h2>जानकारी के स्रोत</h2>

{sources}

<p>

<a href="./">← सभी खबरें देखें</a>

</p>

</article>

{related_html}
"""

    write(
        slug + ".html",
        page(
            title,
            body,
            desc,
            path,
            a
        )
    )

    paths.append(path)

    article_card = card(a)

    cards.append(article_card)

    categories.setdefault(
        category, []
    ).append(article_card)

    if real_image(a):

        real_count += 1

        print("Real image:", slug)

    else:

        fallback_count += 1

        print("Fallback image:", slug)


# =====================================
# HOMEPAGE
# =====================================

home = (
    '<h1 class="section-title">'
    'आज की ट्रेंडिंग खबरें</h1>'
    '<div class="grid">'
    + (
        "".join(cards)
        or "<p>अभी कोई प्रकाशित खबर नहीं है।</p>"
    )
    + "</div>"
)

write(
    "index.html",
    page(
        "आज की ट्रेंडिंग खबरें",
        home,
        "भारत की ताजा ट्रेंडिंग खबरें हिंदी में।"
    )
)


# =====================================
# CATEGORY PAGE
# =====================================

category_body = (
    '<h1 class="section-title">'
    'खबरों की कैटेगरी</h1>'
)

for category, items in categories.items():

    category_body += (
        '<h2 class="section-title">'
        + E(category)
        + '</h2><div class="grid">'
        + "".join(items)
        + "</div>"
    )

write(
    "categories.html",
    page(
        "कैटेगरी",
        category_body,
        "कैटेगरी के अनुसार खबरें पढ़ें।",
        "/categories.html"
    )
)

paths.append("/categories.html")


# =====================================
# IMPORTANT WEBSITE PAGES
# =====================================

pages = {

    "about": (
        "हमारे बारे में",
        "Trend Khabar 24 भारत के ट्रेंडिंग "
        "विषयों पर हिंदी में AI-सहायता प्राप्त "
        "जानकारी उपलब्ध कराता है।"
    ),

    "editorial": (
        "संपादकीय नीति",
        "हम विश्वसनीय स्रोतों पर आधारित जानकारी "
        "प्रस्तुत करने का प्रयास करते हैं। "
        "स्वचालित जांच में त्रुटियां संभव हैं। "
        "किसी सुधार के लिए संपर्क करें।"
    ),

    "privacy": (
        "गोपनीयता नीति",
        "इस संस्करण में वेबसाइट स्वयं उपयोगकर्ता "
        "खाते या कुकी नहीं बनाती। होस्टिंग सेवा "
        "अनुरोध लॉग रख सकती है। विज्ञापन या "
        "एनालिटिक्स जोड़ने पर नीति अपडेट की जाएगी।"
    ),

    "terms": (
        "नियम और शर्तें",
        "वेबसाइट की जानकारी सामान्य उपयोग के लिए "
        "है। महत्वपूर्ण निर्णय लेने से पहले "
        "मूल और आधिकारिक स्रोत जांचें।"
    ),

    "contact": (
        "संपर्क",
        C.get("contact")
        or "संपर्क विवरण अभी उपलब्ध नहीं है।"
    )
}

for key, (title, body) in pages.items():

    path = "/" + key + ".html"

    write(
        key + ".html",
        page(
            title,
            f"<article><h1>{E(title)}</h1>"
            f"<p>{E(body)}</p></article>",
            body,
            path
        )
    )

    paths.append(path)


# =====================================
# ROBOTS.TXT
# =====================================

write(
    "robots.txt",
    "User-agent: *\n"
    "Allow: /\n"
    f"Sitemap: {BASE}/sitemap.xml\n"
)


# =====================================
# XML SITEMAP
# =====================================

sitemap = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<urlset xmlns="http://www.sitemaps.org/'
    'schemas/sitemap/0.9">'
)

for path in dict.fromkeys(paths):

    sitemap += (
        "<url><loc>"
        + escape(BASE + path)
        + "</loc></url>"
    )

sitemap += "</urlset>"

write("sitemap.xml", sitemap)


# =====================================
# RSS FEED
# =====================================

rss = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<rss version="2.0" '
    'xmlns:media="http://search.yahoo.com/mrss/">'
    '<channel>'
    "<title>" + escape(NAME) + "</title>"
    "<link>" + escape(BASE + "/") + "</link>"
    "<description>Hindi Trending News</description>"
    "<language>hi</language>"
)

for a in A[:50]:

    url = (
        BASE
        + "/"
        + str(a["slug"])
        + ".html"
    )

    rss += (
        "<item>"
        "<title>"
        + escape(str(a.get("title", "")))
        + "</title>"
        "<link>"
        + escape(url)
        + "</link>"
        "<guid>"
        + escape(url)
        + "</guid>"
        "<description>"
        + escape(str(a.get("description", "")))
        + "</description>"
    )

    photo = real_image(a)

    if photo:

        photo_url = BASE + "/" + photo

        rss += (
            f'<media:thumbnail '
            f'url="{E(photo_url)}"/>'
        )

    rss += "</item>"

rss += "</channel></rss>"

write("rss.xml", rss)


# =====================================
# GITHUB PAGES
# =====================================

write(".nojekyll", "")


# =====================================
# BUILD REPORT
# =====================================

print("=" * 50)

print("WEBSITE BUILD REPORT")

print("Website build successful")

print("Published articles:", len(cards))

print("Real images:", real_count)

print("Fallback images:", fallback_count)

print("Categories:", len(categories))

print("Website URL:", BASE)

print("=" * 50)
