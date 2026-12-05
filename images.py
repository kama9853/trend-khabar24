import json
import re
import html
import time
import io
import urllib.request
import urllib.parse
import urllib.error
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
OUTPUT = ROOT / "public" / "images"

OUTPUT.mkdir(parents=True, exist_ok=True)

VERSION = 9
MAX_BYTES = 32 * 1024 * 1024

HEADERS = {
    "User-Agent": (
        "TrendKhabar24/9.0 "
        "(https://github.com/kama9853/trend-khabar24)"
    ),
    "Accept": "*/*"
}

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = ImageOps = None

CACHE = {}

STOP = set("""
the and with from news latest today
breaking trending photo image reference
file jpg jpeg png webp announces
announced new release released update
about after before during offers report
official details information
""".split())

GENERIC = set("""
team game sports football cricket
movie film concert album poster logo
stage city weather police accident
security event world cup school building
factory fire market technology
performance tournament league
""".split())

BAD = re.compile(
    r"blank|signature|autograph|"
    r"\bsig\b|placeholder|white square|"
    r"test image|coat of arms|"
    r"election results|\bchart\b|"
    r"\bgraph\b|\bdiagram\b|"
    r"watermark|stock certificate",
    re.I
)


def clean(value):
    return html.unescape(
        re.sub(
            r"<[^>]+>",
            "",
            str(value or "")
        )
    ).strip()


def normalize(value):
    value = unicodedata.normalize(
        "NFKC",
        clean(value)
    )

    return " ".join(
        value.replace("_", " ")
        .casefold()
        .split()
    )


def words(value):
    return {
        w.casefold()
        for w in re.findall(
            r"[^\W_]+",
            normalize(value)
        )
        if len(w) >= 2
        and not w.isdigit()
        and w not in STOP
    }


def request(url, limit=MAX_BYTES):

    parsed = urllib.parse.urlsplit(url)

    if parsed.scheme != "https":
        raise ValueError("HTTPS required")

    if parsed.username or parsed.password:
        raise ValueError("Invalid URL")

    for attempt in range(3):

        try:

            req = urllib.request.Request(
                url,
                headers=HEADERS
            )

            with urllib.request.urlopen(
                req,
                timeout=20
            ) as response:

                data = response.read(limit + 1)

            if len(data) > limit:
                raise ValueError(
                    "Response too large"
                )

            return data

        except urllib.error.HTTPError as error:

            if error.code not in (
                429, 500, 502, 503, 504
            ):
                raise

            if attempt == 2:
                raise

            time.sleep(5 * (attempt + 1))

        except (
            urllib.error.URLError,
            TimeoutError
        ):

            if attempt == 2:
                raise

            time.sleep(3 * (attempt + 1))


def api(url, params):

    address = (
        url + "?" +
        urllib.parse.urlencode(params)
    )

    if address in CACHE:
        return CACHE[address]

    data = json.loads(
        request(
            address,
            8 * 1024 * 1024
        )
    )

    if "error" in data:
        raise ValueError(
            str(data["error"])
        )

    if len(CACHE) >= 1000:
        CACHE.clear()

    CACHE[address] = data

    return data


def license_ok(name, url, author):

    if name == "Public domain":
        return True

    if name == "CC0":
        return url.startswith(
            "https://creativecommons.org/"
        )

    return bool(
        re.fullmatch(
            r"CC BY(?:-SA)? [234]\.0",
            name
        )
        and url.startswith(
            "https://creativecommons.org/"
        )
        and author
    )


def commons(query, filename=None):

    params = {
        "action": "query",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 1200,
        "format": "json",
        "formatversion": 2
    }

    if filename:

        params["titles"] = (
            "File:" +
            filename.removeprefix("File:")
        )

    else:

        params.update({
            "generator": "search",
            "gsrsearch": (
                query + " filetype:bitmap"
            ),
            "gsrnamespace": 6,
            "gsrlimit": 20
        })

    data = api(
        "https://commons.wikimedia.org/w/api.php",
        params
    )

    pages = data.get(
        "query", {}
    ).get("pages", [])

    pages.sort(
        key=lambda p: p.get("index", 999)
    )

    for page in pages:

        title = page.get("title", "")

        if BAD.search(title):
            continue

        for item in page.get(
            "imageinfo", []
        )[:1]:

            metadata = item.get(
                "extmetadata", {}
            )

            def meta(key):

                return clean(
                    metadata.get(
                        key, {}
                    ).get("value", "")
                )

            license_name = meta(
                "LicenseShortName"
            )

            license_url = meta(
                "LicenseUrl"
            )

            author = meta("Artist")

            if not license_ok(
                license_name,
                license_url,
                author
            ):
                continue

            if meta("Restrictions"):
                continue

            if "non-commercial" in meta(
                "Permission"
            ).lower():
                continue

            if item.get("width", 0) < 600:
                continue

            if item.get("height", 0) < 300:
                continue

            if item.get("mime") not in (
                "image/jpeg",
                "image/png",
                "image/webp"
            ):
                continue

            yield {
                "title": title,
                "description": meta(
                    "ImageDescription"
                )[:1500],
                "url": (
                    item.get("thumburl")
                    or item.get("url")
                ),
                "source": item.get(
                    "descriptionurl", ""
                ),
                "license": license_name,
                "license_url": license_url,
                "author": author
            }


def openverse(query):

    data = api(
        "https://api.openverse.org/v1/images/",
        {
            "q": query,
            "license": "cc0,pdm,by,by-sa",
            "page_size": 20,
            "mature": "false"
        }
    )

    for item in data.get("results", []):

        url = item.get("url") or ""

        parsed = urllib.parse.urlsplit(url)

        if parsed.hostname != (
            "upload.wikimedia.org"
        ):
            continue

        filename = urllib.parse.unquote(
            parsed.path.rsplit("/", 1)[-1]
        )

        if filename:
            yield from commons(
                query,
                filename
            )


def language_code(value):

    value = str(value or "en").lower()

    if re.fullmatch(r"[a-z]{2,3}", value):
        return value

    return "en"


def wikipedia(query, language):

    language = language_code(language)

    data = api(
        f"https://{language}.wikipedia.org/w/api.php",
        {
            "action": "query",
            "titles": query,
            "redirects": 1,
            "prop": "pageimages|langlinks",
            "piprop": "name",
            "pilicense": "free",
            "lllang": "en",
            "format": "json",
            "formatversion": 2
        }
    )

    for page in data.get(
        "query", {}
    ).get("pages", []):

        if page.get("missing"):
            continue

        if normalize(
            page.get("title", "")
        ) != normalize(query):
            continue

        filename = page.get("pageimage")

        if filename:

            for result in commons(
                query,
                filename
            ):

                result["entity_match"] = True

                yield result


def entity_images(query, language):

    language = language_code(language)

    for lang in dict.fromkeys(
        [language, "en"]
    ):

        data = api(
            "https://www.wikidata.org/w/api.php",
            {
                "action": "wbsearchentities",
                "search": query,
                "language": lang,
                "uselang": lang,
                "limit": 5,
                "format": "json"
            }
        )

        matches = [
            item
            for item in data.get("search", [])
            if normalize(
                item.get("label", "")
            ) == normalize(query)
        ]

        if len(matches) != 1:
            continue

        entity_id = matches[0].get("id", "")

        if not re.fullmatch(
            r"Q[0-9]+",
            entity_id
        ):
            continue

        data = api(
            "https://www.wikidata.org/w/api.php",
            {
                "action": "wbgetentities",
                "ids": entity_id,
                "props": "claims|labels",
                "languages": "en",
                "format": "json"
            }
        )

        entity = data.get(
            "entities", {}
        ).get(entity_id, {})

        english = entity.get(
            "labels", {}
        ).get(
            "en", {}
        ).get("value", query)

        for claim in entity.get(
            "claims", {}
        ).get("P18", []):

            filename = claim.get(
                "mainsnak", {}
            ).get(
                "datavalue", {}
            ).get("value")

            if not isinstance(filename, str):
                continue

            for result in commons(
                english,
                filename
            ):

                result["entity_match"] = True
                result["entity_label"] = english

                yield result


def queries(article):

    output = []

    values = [
        article.get("image_query", ""),
        article.get("topic", ""),
        article.get("title", "")
    ]

    for value in values:

        if isinstance(value, list):
            value = ", ".join(
                map(str, value)
            )

        for part in re.split(
            r"[,;|\n]",
            str(value or "")
        ):

            part = part.strip()

            if not 2 <= len(part) <= 150:
                continue

            if not words(part):
                continue

            output.append(part)

    return list(dict.fromkeys(output))


def context_ok(article, result):

    context = normalize(
        str(article.get("title", "")) +
        " " +
        str(article.get("topic", "")) +
        " " +
        str(article.get("image_query", ""))
    )

    candidate = normalize(
        result.get("title", "") +
        " " +
        result.get("description", "")
    )

    if BAD.search(
        result.get("title", "")
    ):
        return False

    if "jeep" in context:

        if any(
            word in candidate
            for word in (
                "aircraft",
                "airplane",
                "grumman",
                "torpedo bomber",
                "warplane"
            )
        ):
            return False

        if "jeep" not in candidate:
            return False

    if "avengers" in context:

        if any(
            word in candidate
            for word in (
                "aircraft",
                "torpedo bomber",
                "grumman"
            )
        ):
            return False

    return True


def relevance_score(query, result):

    query_words = words(query) - GENERIC

    title_words = words(
        result.get("title", "")
    )

    description_words = words(
        result.get("description", "")
    )

    if not query_words:
        return 0

    matched = query_words & title_words

    if (
        len(query_words) >= 2
        and query_words <= title_words
    ):
        return 100

    if (
        len(query_words) >= 2
        and query_words <= (
            title_words | description_words
        )
        and len(matched) >= 1
    ):
        return 85

    if result.get("entity_match"):

        label = normalize(
            result.get("entity_label", query)
        )

        if label:
            return 80

    return 0


def save(data, slug):

    if Image is not None:

        with Image.open(
            io.BytesIO(data)
        ) as image:

            if (
                image.width * image.height
                > 40000000
            ):
                raise ValueError(
                    "Pixel limit"
                )

            image = ImageOps.exif_transpose(
                image
            ).convert("RGB")

            if image.width < 300:
                raise ValueError(
                    "Small image"
                )

            if image.height < 200:
                raise ValueError(
                    "Small image"
                )

            if max(
                high - low
                for low, high
                in image.getextrema()
            ) < 12:
                raise ValueError(
                    "Blank image"
                )

            image.thumbnail(
                (1200, 800),
                Image.Resampling.LANCZOS
            )

            filename = slug + ".jpg"

            temporary = OUTPUT / (
                slug + ".tmp"
            )

            image.save(
                temporary,
                "JPEG",
                quality=85,
                optimize=True
            )

            temporary.replace(
                OUTPUT / filename
            )

            return filename

    if data.startswith(b"\xff\xd8\xff"):
        extension = ".jpg"

    elif data.startswith(
        b"\x89PNG\r\n\x1a\n"
    ):
        extension = ".png"

    elif (
        data[:4] == b"RIFF"
        and data[8:12] == b"WEBP"
    ):
        extension = ".webp"

    else:
        raise ValueError("Invalid image")

    filename = slug + extension

    (OUTPUT / filename).write_bytes(data)

    return filename


def category_style(category):

    value = normalize(category)

    groups = [
        (
            ["sport", "खेल", "খেলা",
             "スポーツ", "esport", "deport"],
            "#064e3b", "#16a34a", "SPORTS"
        ),
        (
            ["tech", "तकनीक",
             "テクノロジー", "tecnolog"],
            "#172554", "#2563eb", "TECH"
        ),
        (
            ["business", "econom", "finance",
             "व्यापार", "経済", "अर्थ"],
            "#134e4a", "#0d9488", "BUSINESS"
        ),
        (
            ["entertain", "movie", "cinema",
             "मनोरंजन", "映画"],
            "#581c87", "#9333ea", "ENTERTAINMENT"
        ),
        (
            ["politic", "राजनीति", "政治"],
            "#450a0a", "#b91c1c", "POLITICS"
        ),
        (
            ["weather", "मौसम", "天気"],
            "#0c4a6e", "#0284c7", "WEATHER"
        ),
        (
            ["auto", "vehicle", "car"],
            "#27272a", "#71717a", "AUTOMOTIVE"
        ),
        (
            ["health", "स्वास्थ्य", "健康"],
            "#064e3b", "#059669", "HEALTH"
        )
    ]

    for keys, dark, light, label in groups:

        if any(
            key in value
            for key in keys
        ):
            return dark, light, label

    return (
        "#101c32",
        "#334e78",
        "NEWS"
    )


def fallback(article):

    slug = article["slug"]

    category = html.escape(
        str(article.get("category", "News"))
    )

    dark, light, label = category_style(
        article.get("category", "")
    )

    filename = slug + ".svg"

    svg = f"""
<svg xmlns="http://www.w3.org/2000/svg"
 width="1200" height="675"
 viewBox="0 0 1200 675">

<defs>
<linearGradient id="bg"
 x1="0%" y1="0%"
 x2="100%" y2="100%">
<stop stop-color="{dark}"/>
<stop offset="100%"
 stop-color="{light}"/>
</linearGradient>
</defs>

<rect width="1200" height="675"
 fill="url(#bg)"/>

<circle cx="1080" cy="90" r="280"
 fill="white" opacity=".07"/>

<circle cx="90" cy="630" r="300"
 fill="white" opacity=".05"/>

<rect x="80" y="80" width="14"
 height="100" fill="#ef4444"/>

<g font-family="Arial,sans-serif"
 fill="white" text-anchor="middle">

<text x="600" y="260"
 font-size="62"
 font-weight="bold">{category}</text>

<text x="600" y="340"
 font-size="30"
 letter-spacing="5">{label}</text>

<text x="600" y="465"
 font-size="52"
 font-weight="bold">TREND
<tspan fill="#ff5252"> KHABAR 24</tspan>
</text>

<text x="600" y="540"
 font-size="23"
 opacity=".8">NEWS ILLUSTRATION</text>

</g>
</svg>
"""

    (OUTPUT / filename).write_text(
        svg,
        encoding="utf-8"
    )

    return {
        "path": "images/" + filename,
        "alt": (
            "News illustration - " +
            str(article.get("category", ""))
        ),
        "source": "",
        "author": "Trend Khabar 24",
        "license": "",
        "license_url": "",
        "fallback": True,
        "image_version": VERSION
    }


def create(article):

    slug = article["slug"]

    language = language_code(
        article.get("language", "en")
    )

    seen = set()

    for query in queries(article):

        providers = [
            (
                "commons",
                lambda: commons(query)
            ),
            (
                "wikipedia",
                lambda: wikipedia(
                    query,
                    language
                )
            ),
            (
                "wikidata",
                lambda: entity_images(
                    query,
                    language
                )
            ),
            (
                "openverse",
                lambda: openverse(query)
            )
        ]

        for provider, search in providers:

            try:

                candidates = []

                for result in search():

                    url = result.get("url") or ""

                    parsed = urllib.parse.urlsplit(
                        url
                    )

                    if parsed.scheme != "https":
                        continue

                    if parsed.hostname != (
                        "upload.wikimedia.org"
                    ):
                        continue

                    if url in seen:
                        continue

                    if not context_ok(
                        article,
                        result
                    ):
                        continue

                    score = relevance_score(
                        query,
                        result
                    )

                    if score < 80:
                        continue

                    candidates.append(
                        (score, result)
                    )

                candidates.sort(
                    key=lambda x: x[0],
                    reverse=True
                )

                for score, result in candidates:

                    url = result["url"]

                    if url in seen:
                        continue

                    seen.add(url)

                    try:

                        filename = save(
                            request(url),
                            slug
                        )

                        print(
                            "FOUND",
                            slug,
                            provider,
                            result["title"],
                            "score:",
                            score
                        )

                        return {
                            "path": (
                                "
