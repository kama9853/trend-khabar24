import json
import re
import html
import time
import urllib.request
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
OUTPUT = ROOT / "public" / "images"

OUTPUT.mkdir(parents=True, exist_ok=True)

API = "https://commons.wikimedia.org/w/api.php"

HEADERS = {
    "User-Agent": (
        "TrendKhabar24/2.0 "
        "(https://github.com/kama9853/trend-khabar24)"
    ),
    "Accept": "*/*"
}

LICENSES = {
    "CC0",
    "CC BY 4.0",
    "CC BY 3.0",
    "CC BY 2.0",
    "CC BY-SA 4.0",
    "CC BY-SA 3.0",
    "CC BY-SA 2.0",
    "Public domain"
}

MAX_SIZE = 8 * 1024 * 1024


def clean(value):
    return html.unescape(
        re.sub(r"<[^>]+>", "", str(value))
    ).strip()


def valid_image_url(url):
    if not isinstance(url, str):
        return False

    parsed = urllib.parse.urlparse(url)

    return (
        parsed.scheme == "https"
        and parsed.hostname == "upload.wikimedia.org"
        and parsed.username is None
        and parsed.password is None
    )


def request(url, limit=MAX_SIZE):
    last_error = None

    for attempt in range(2):
        try:
            req = urllib.request.Request(
                url,
                headers=HEADERS
            )

            with urllib.request.urlopen(
                req,
                timeout=15
            ) as response:

                data = response.read(limit + 1)

                if len(data) > limit:
                    raise ValueError("Response too large")

                return data

        except Exception as error:
            last_error = error

            if attempt == 0:
                time.sleep(2)

    raise last_error


def search_images(topic):
    if not topic:
        return []

    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": topic + " filetype:bitmap",
        "gsrnamespace": 6,
        "gsrlimit": 10,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 1000,
        "format": "json",
        "formatversion": 2
    }

    url = API + "?" + urllib.parse.urlencode(params)

    data = json.loads(request(url))

    pages = data.get("query", {}).get("pages", [])

    results = []

    for page in sorted(
        pages,
        key=lambda p: p.get("index", 999)
    ):

        infos = page.get("imageinfo", [])

        if not infos:
            continue

        info = infos[0]
        meta = info.get("extmetadata", {})

        license_name = clean(
            meta.get("LicenseShortName", {}).get(
                "value", ""
            )
        )

        if license_name not in LICENSES:
            continue

        if info.get("width", 0) < 600:
            continue

        mime = info.get("mime", "")

        if mime not in ("image/jpeg", "image/png"):
            continue

        author = clean(
            meta.get("Artist", {}).get("value", "")
        )

        license_url = meta.get(
            "LicenseUrl", {}
        ).get("value", "")

        if license_name.startswith("CC BY"):
            if not author or not license_url:
                continue

        urls = [
            info.get("thumburl"),
            info.get("url")
        ]

        urls = list(dict.fromkeys(
            u for u in urls if valid_image_url(u)
        ))

        if not urls:
            continue

        results.append({
            "urls": urls,
            "source": info.get("descriptionurl", ""),
            "license": license_name,
            "license_url": license_url,
            "author": author,
            "mime": mime
        })

    return results


def fallback(article):
    category = html.escape(
        str(article.get("category", "ताजा खबर"))
    )

    slug = article["slug"]
    filename = slug + ".svg"

    svg = f"""<svg
xmlns="http://www.w3.org/2000/svg"
width="1200"
height="675"
viewBox="0 0 1200 675">

<defs>
<linearGradient id="bg" x2="1" y2="1">
<stop stop-color="#101c32"/>
<stop offset="1" stop-color="#34557d"/>
</linearGradient>
</defs>

<rect width="1200"
height="675"
fill="url(#bg)"/>

<rect x="90"
y="90"
width="160"
height="12"
fill="#ef4444"/>

<text x="600"
y="300"
text-anchor="middle"
font-family="sans-serif"
font-size="65"
font-weight="bold"
fill="white">{category}</text>

<text x="600"
y="430"
text-anchor="middle"
font-family="sans-serif"
font-size="48"
font-weight="bold"
fill="white">TREND KHABAR 24</text>

<text x="600"
y="510"
text-anchor="middle"
font-family="sans-serif"
font-size="26"
fill="#cbd5e1">LATEST TRENDING NEWS</text>

</svg>"""

    (OUTPUT / filename).write_text(
        svg,
        encoding="utf-8"
    )

    return {
        "path": "images/" + filename,
        "alt": "Trend Khabar 24 - " + str(
            article.get("category", "")
        ),
        "source": "",
        "author": "Trend Khabar 24",
        "license": "",
        "license_url": "",
        "fallback": True
    }


def create_image(article):
    slug = str(article.get("slug", ""))

    if not re.fullmatch(r"[a-zA-Z0-9_-]+", slug):
        raise ValueError("Invalid article slug")

    topic = str(article.get("topic", "")).strip()

    queries = []

    if topic:
        queries.append(topic)

    image_query = str(
        article.get("image_query", "")
    ).strip()

    if image_query:
        queries.insert(0, image_query)

    title = str(article.get("title", "")).strip()

    if title:
        queries.append(title)

    queries = list(dict.fromkeys(queries))

    for query in queries[:3]:

        try:
            results = search_images(query)

        except Exception as error:
            print("Search warning:", query, error)
            continue

        for result in results[:3]:

            for url in result["urls"]:

                try:
                    data = request(url)

                    if data.startswith(b"\xff\xd8\xff"):
                        extension = ".jpg"

                    elif data.startswith(
                        b"\x89PNG\r\n\x1a\n"
                    ):
                        extension = ".png"

                    else:
                        raise ValueError(
                            "Invalid image format"
                        )

                    filename = slug + extension

                    (OUTPUT / filename).write_bytes(data)

                    print("Real image downloaded:", query)

                    return {
                        "path": "images/" + filename,
                        "alt": "विषय से संबंधित संदर्भ चित्र",
                        "source": result["source"],
                        "author": result["author"],
                        "license": result["license"],
                        "license_url": result["license_url"],
                        "fallback": False
                    }

                except Exception as error:
                    print("Download warning:", str(error))

    print("Fallback thumbnail:", topic)

    return fallback(article)


def main():
    total = 0
    real_images = 0
    fallback_images = 0
    skipped = 0
    errors = 0

    for path in sorted(CONTENT.glob("*.json")):

        try:
            article = json.loads(
                path.read_text(encoding="utf-8")
            )

            if not article.get("published"):
                continue

            image = article.get("image", {})

            if isinstance(image, dict):

                old_path = image.get("path", "")

                if (
                    old_path
                    and not image.get("fallback", False)
                    and (ROOT / "public" / old_path).is_file()
                ):
                    skipped += 1
                    continue

            new_image = create_image(article)

            article["image"] = new_image

            path.write_text(
                json.dumps(
                    article,
                    ensure_ascii=False,
                    indent=2
                ),
                encoding="utf-8"
            )

            total += 1

            if new_image.get("fallback"):
                fallback_images += 1
            else:
                real_images += 1

            print(
                "Thumbnail ready:",
                article.get("title", "")
            )

        except Exception as error:
            errors += 1
            print("Image error:", path.name, str(error))

    print("=" * 40)
    print("IMAGE GENERATION REPORT")
    print("Total processed:", total)
    print("Real images:", real_images)
    print("Fallback images:", fallback_images)
    print("Already available:", skipped)
    print("Errors:", errors)
    print("=" * 40)


if __name__ == "__main__":
    main()
