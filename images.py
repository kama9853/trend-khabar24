import json
import re
import html
import urllib.request
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
OUTPUT = ROOT / "public" / "images"

OUTPUT.mkdir(parents=True, exist_ok=True)

API = "https://commons.wikimedia.org/w/api.php"

HEADERS = {
    "User-Agent": "TrendKhabar24/1.0 (News thumbnail system)"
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


def clean(value):
    return html.unescape(
        re.sub(r"<[^>]+>", "", str(value))
    ).strip()


def request(url):
    req = urllib.request.Request(
        url,
        headers=HEADERS
    )

    with urllib.request.urlopen(
        req, timeout=25
    ) as response:
        return response.read()


def search_image(topic):
    if not topic:
        return None

    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": topic + " filetype:bitmap",
        "gsrnamespace": 6,
        "gsrlimit": 8,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 1000,
        "format": "json"
    }

    url = API + "?" + urllib.parse.urlencode(params)

    data = json.loads(request(url))

    pages = data.get("query", {}).get("pages", {})

    for page in sorted(
        pages.values(),
        key=lambda p: p.get("index", 999)
    ):
        infos = page.get("imageinfo", [])

        if not infos:
            continue

        info = infos[0]
        meta = info.get("extmetadata", {})

        license_name = clean(
            meta.get("LicenseShortName", {}).get("value", "")
        )

        if license_name not in LICENSES:
            continue

        if info.get("width", 0) < 600:
            continue

        mime = info.get("mime", "")

        if mime not in (
            "image/jpeg",
            "image/png"
        ):
            continue

        author = clean(
            meta.get("Artist", {}).get("value", "")
        )

        if not author and license_name.startswith("CC BY"):
            continue

        return {
            "url": info.get("thumburl", info.get("url")),
            "source": info.get("descriptionurl", ""),
            "license": license_name,
            "license_url": meta.get(
                "LicenseUrl", {}
            ).get("value", ""),
            "author": author,
            "mime": mime
        }

    return None


def fallback(article):
    category = html.escape(
        str(article.get("category", "ताजा खबर"))
    )

    slug = article["slug"]
    filename = slug + ".svg"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg"
    width="1200" height="675" viewBox="0 0 1200 675">
    <defs>
    <linearGradient id="bg" x2="1" y2="1">
    <stop stop-color="#101c32"/>
    <stop offset="1" stop-color="#34557d"/>
    </linearGradient>
    </defs>
    <rect width="1200" height="675" fill="url(#bg)"/>
    <rect x="90" y="90" width="150" height="12"
    fill="#ef4444"/>
    <text x="600" y="310" text-anchor="middle"
    font-family="sans-serif" font-size="65"
    font-weight="bold" fill="white">{category}</text>
    <text x="600" y="440" text-anchor="middle"
    font-family="sans-serif" font-size="42"
    font-weight="bold" fill="white">
    TREND KHABAR 24</text>
    </svg>"""

    (OUTPUT / filename).write_text(
        svg, encoding="utf-8"
    )

    return {
        "path": "images/" + filename,
        "alt": article.get("title", ""),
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

    topic = article.get("topic", "")

    try:
        result = search_image(topic)

        if result:
            url = result["url"]

            if not url.startswith(
                "https://upload.wikimedia.org/"
            ):
                raise ValueError("Invalid image URL")

            data = request(url)

            if len(data) > 8 * 1024 * 1024:
                raise ValueError("Image too large")

            if data.startswith(b"\xff\xd8\xff"):
                extension = ".jpg"
            elif data.startswith(b"\x89PNG\r\n\x1a\n"):
                extension = ".png"
            else:
                raise ValueError("Invalid image format")

            filename = slug + extension

            (OUTPUT / filename).write_bytes(data)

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
        print("Image warning:", topic, str(error))

    return fallback(article)


def main():
    total = 0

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
                    continue

            article["image"] = create_image(article)

            path.write_text(
                json.dumps(
                    article,
                    ensure_ascii=False,
                    indent=2
                ),
                encoding="utf-8"
            )

            total += 1

            print(
                "Thumbnail ready:",
                article.get("title", "")
            )

        except Exception as error:
            print("Image error:", path.name, str(error))

    print("Total thumbnails:", total)


if __name__ == "__main__":
    main()
