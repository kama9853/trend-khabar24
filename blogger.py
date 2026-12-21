import os
import json
import time
import html
import hashlib
from pathlib import Path
from urllib.parse import quote, urlparse

import requests

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
PUBLIC = ROOT / "public"

SITE_URL = "https://trend-khabar24.pages.dev"

CLIENT_ID = os.getenv("BLOGGER_CLIENT_ID")
CLIENT_SECRET = os.getenv("BLOGGER_CLIENT_SECRET")
REFRESH_TOKEN = os.getenv("BLOGGER_REFRESH_TOKEN")
BLOG_ID = os.getenv("BLOGGER_BLOG_ID")

API = "https://www.googleapis.com/blogger/v3"

SESSION = requests.Session()


class QuotaError(Exception):
    pass


def escape(value):
    return html.escape(str(value or ""), quote=True)


def safe_url(value):
    value = str(value or "")
    if urlparse(value).scheme in ("https", "http"):
        return escape(value)
    return ""


def authenticate():
    if not all([
        CLIENT_ID,
        CLIENT_SECRET,
        REFRESH_TOKEN,
        BLOG_ID
    ]):
        raise RuntimeError("Blogger secrets missing")

    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "refresh_token": REFRESH_TOKEN,
            "grant_type": "refresh_token"
        },
        timeout=60
    )

    response.raise_for_status()

    token = response.json()["access_token"]

    SESSION.headers.update({
        "Authorization": "Bearer " + token,
        "Content-Type": "application/json"
    })

    print("Blogger connected successfully", flush=True)


def request(method, path, **kwargs):
    for attempt in range(4):

        response = SESSION.request(
            method,
            API + path,
            timeout=90,
            **kwargs
        )

        if response.status_code in (403, 429):
            raise QuotaError(
                "Blogger quota or permission restriction"
            )

        if response.status_code == 401:
            authenticate()
            continue

        if response.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue

        response.raise_for_status()

        if response.content:
            return response.json()

        return {}

    raise RuntimeError("Blogger request failed")


def existing_posts():

    posts = {}
    page_token = None

    while True:

        params = {
            "maxResults": 100,
            "fetchBodies": "true",
            "status": "live",
            "view": "ADMIN"
        }

        if page_token:
            params["pageToken"] = page_token

        data = request(
            "GET",
            f"/blogs/{BLOG_ID}/posts",
            params=params
        )

        for post in data.get("items", []):

            for label in post.get("labels", []):

                if label.startswith("TK24-") and not label.startswith("TK24-SYNC-"):
                    slug = label[5:]
                    posts[slug] = post

        page_token = data.get("nextPageToken")

        if not page_token:
            break

    return posts


def image_html(article):

    image = article.get("image") or {}
    if image.get("generated") or image.get("graphic") or image.get("contextual"):
        return ""
    if image.get("image_version") not in (13, 14, 15, 16, 17, 18, 23, 24):
        return ""

    remote = str(image.get("remote_url") or "")
    if urlparse(remote).scheme == "https" and urlparse(remote).netloc == "i.ibb.co":
        url = remote
    else:
        path = str(image.get("path") or "")
        if not path.startswith("images/"):
            return ""
        file = (PUBLIC / path).resolve()
        if not file.is_relative_to(PUBLIC.resolve()) or not file.is_file():
            return ""
        if image.get("image_version") not in (13, 14, 15, 16, 17, 18, 23, 24):
            return ""
        url = SITE_URL + "/" + quote(path, safe="/")

    alt = escape(
        image.get("alt") or article.get("title")
    )

    output = (
        '<figure style="margin:15px 0;">'
        f'<img src="{escape(url)}" '
        f'alt="{alt}" '
        'style="width:100%;height:auto;'
        'border-radius:10px;" />'
    )

    if image.get("graphic"):
        output += "<figcaption>Editorial graphic — not a news photo.</figcaption>"
    elif image.get("generated"):

        output += (
            '<figcaption>'
            '<strong>AI-generated illustration '
            '— Not an actual news photograph.</strong>'
            '</figcaption>'
        )

    else:

        output += (
            "<figcaption>"
            "Reference photograph. "
            f"Credit: {escape(image.get('author'))} "
            f"| {escape(image.get('license'))}"
        )

        source = safe_url(image.get("source"))
        license_url = safe_url(
            image.get("license_url")
        )

        if source:
            output += (
                f' | <a href="{source}">'
                'Image source</a>'
            )

        if license_url:
            output += (
                f' | <a href="{license_url}">'
                'License</a>'
            )

        if image.get("modified"):
            output += " | Resized or modified"

        output += "</figcaption>"

    output += "</figure>"

    return output


def article_html(article):

    parts = []

    image = image_html(article)

    if image:
        parts.append(image)

    description = article.get("description")

    if description:
        parts.append(
            f"<p><strong>{escape(description)}"
            "</strong></p>"
        )

    paragraphs = article.get("paragraphs") or []

    if isinstance(paragraphs, str):
        paragraphs = paragraphs.split("\n")

    for paragraph in paragraphs:

        if isinstance(paragraph, dict):

            heading = paragraph.get("heading")

            if heading:
                parts.append(
                    f"<h2>{escape(heading)}</h2>"
                )

            paragraph = (
                paragraph.get("text")
                or paragraph.get("content")
                or ""
            )

        if paragraph:
            parts.append(
                f"<p>{escape(paragraph)}</p>"
            )

    sources = article.get("sources") or []

    if sources:

        parts.append("<h3>News Sources</h3><ul>")

        for source in sources:

            if not isinstance(source, dict):
                continue

            url = safe_url(source.get("url"))

            title = escape(
                source.get("title") or "News source"
            )

            if url:
                parts.append(
                    f'<li><a href="{url}" '
                    'target="_blank" '
                    'rel="noopener noreferrer">'
                    f"{title}</a></li>"
                )

        parts.append("</ul>")

    slug = quote(str(article["slug"]), safe="")

    original = SITE_URL + "/" + slug + ".html"

    parts.append(
        '<hr><p>Original article: '
        f'<a href="{escape(original)}">'
        'Trend Khabar 24</a></p>'
    )

    return "\n".join(parts)


def labels_for(article):

    labels = [
        "TK24-" + str(article["slug"]),
        "Trend Khabar 24",
        article.get("category"),
        article.get("country"),
        article.get("language"),
        *[k for k in (article.get("keywords") or [])[:5] if isinstance(k,str) and "," not in k]
    ]

    return list(dict.fromkeys(
        str(label)[:200]
        for label in labels
        if label
    ))


def fingerprint(article):

    data = {
        "title": article.get("title"),
        "description": article.get("description"),
        "paragraphs": article.get("paragraphs"),
        "sources": article.get("sources"),
        "image": article.get("image"),
        "labels": labels_for(article)
    }

    return hashlib.sha256(
        json.dumps(
            data,
            ensure_ascii=False,
            sort_keys=True
        ).encode("utf-8")
    ).hexdigest()[:24]


def payload_for(article):

    signature = fingerprint(article)

    content = article_html(article)

    content += (
        f"\n<!-- TK24-SYNC:{signature} -->"
    )

    labels = labels_for(article)

    labels.append("TK24-SYNC-" + signature)

    return {
        "kind": "blogger#post",
        "title": str(article["title"]),
        "content": content,
        "labels": labels
    }


def publish(article):

    return request(
        "POST",
        f"/blogs/{BLOG_ID}/posts",
        json=payload_for(article)
    )


def update(article, post):

    return request(
        "PATCH",
        f"/blogs/{BLOG_ID}/posts/{post['id']}",
        json=payload_for(article)
    )


def load_articles():

    articles = []

    for file in CONTENT.glob("*.json"):

        try:

            article = json.loads(
                file.read_text(encoding="utf-8")
            )

            if not article.get("published"):
                continue

            if article.get("requires_review"):
                continue

            if not article.get("slug"):
                continue

            if not article.get("title"):
                continue

            articles.append(article)

        except Exception as error:

            print(
                "Invalid article:",
                file.name,
                type(error).__name__,
                flush=True
            )

    return sorted(
        articles,
        key=lambda article: str(
            article.get("created_at")
            or article.get("date")
            or ""
        ),
        reverse=True
    )


def main():

    print(
        "Trend Khabar 24 - Blogger Publisher V2",
        flush=True
    )

    authenticate()

    posts = existing_posts()
    articles = load_articles()

    created = 0
    updated = 0
    skipped = 0
    failed = 0

    print("Existing posts:", len(posts))
    print("Available articles:", len(articles))

    for article in articles:

        slug = str(article["slug"])

        try:

            old_post = posts.get(slug)

            signature = fingerprint(article)

            sync_label = "TK24-SYNC-" + signature

            if old_post:

                if sync_label in old_post.get(
                    "labels", []
                ):

                    skipped += 1
                    continue

                result = update(
                    article,
                    old_post
                )

                posts[slug] = result

                updated += 1

                print(
                    "UPDATED:",
                    article["title"],
                    flush=True
                )

            else:

                result = publish(article)

                posts[slug] = result

                created += 1

                print(
                    "PUBLISHED:",
                    article["title"],
                    flush=True
                )

            time.sleep(3)

        except QuotaError as error:

            print(
                "PENDING:",
                str(error),
                flush=True
            )

            break

        except Exception as error:

            failed += 1

            print(
                "ERROR:",
                slug,
                type(error).__name__,
                flush=True
            )

    print("\nBLOGGER SYNC REPORT")
    print("New posts:", created)
    print("Updated posts:", updated)
    print("Skipped:", skipped)
    print("Failed:", failed)


if __name__ == "__main__":
    main()
