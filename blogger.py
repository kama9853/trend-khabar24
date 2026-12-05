import os
import json
import html
import pathlib
import time
import requests

ROOT = pathlib.Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
SITE = CONFIG["site_url"].rstrip("/")
BLOG_ID = os.environ["BLOGGER_BLOG_ID"].strip()

response = requests.post(
    "https://oauth2.googleapis.com/token",
    data={
        "client_id": os.environ["BLOGGER_CLIENT_ID"].strip(),
        "client_secret": os.environ["BLOGGER_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["BLOGGER_REFRESH_TOKEN"].strip(),
        "grant_type": "refresh_token"
    },
    timeout=30
)

response.raise_for_status()

session = requests.Session()
session.headers.update({
    "Authorization": "Bearer " + response.json()["access_token"]
})

API = f"https://www.googleapis.com/blogger/v3/blogs/{BLOG_ID}"

response = session.get(API, timeout=30)
response.raise_for_status()
print("Connected:", response.json()["name"])

existing = set()
page_token = None

while True:
    params = {
        "maxResults": 100,
        "fetchBodies": "false"
    }

    if page_token:
        params["pageToken"] = page_token

    response = session.get(
        API + "/posts",
        params=params,
        timeout=60
    )
    response.raise_for_status()
    data = response.json()

    for post in data.get("items", []):
        existing.update(post.get("labels", []))

    page_token = data.get("nextPageToken")

    if not page_token:
        break

articles = []

for path in (ROOT / "content").glob("*.json"):
    article = json.loads(path.read_text(encoding="utf-8"))

    if article.get("published") is not True:
        continue

    if article.get("requires_review"):
        continue

    if not article.get("slug") or not article.get("title"):
        continue

    articles.append(article)

articles.sort(
    key=lambda a: a.get("created_at") or a.get("date", ""),
    reverse=True
)

published = 0
skipped = 0
errors = 0

for article in articles:
    slug = article["slug"]
    marker = "TK24-" + slug

    if marker in existing:
        skipped += 1
        continue

    esc = html.escape
    title = article["title"]
    content = []

    image = article.get("image") or {}

    if isinstance(image, dict):
        path = image.get("path", "")

        if path.startswith("images/") and (ROOT / "public" / path).is_file():
            image_url = SITE + "/" + path

            content.append(
                f'<img src="{esc(image_url)}" '
                f'alt="{esc(title)}" '
                'style="width:100%;height:auto;" />'
            )

            credit = " | ".join(
                str(image[k])
                for k in ("author", "license")
                if image.get(k)
            )

            if credit:
                content.append(
                    f"<small>{esc(credit)}</small>"
                )

            for key in ("source", "license_url"):
                url = image.get(key, "")
                if isinstance(url, str) and url.startswith("https://"):
                    content.append(
                        f'<p><a href="{esc(url)}">{esc(key)}</a></p>'
                    )

    for paragraph in article.get("paragraphs", []):
        content.append(f"<p>{esc(str(paragraph))}</p>")

    content.append("<h3>Sources</h3><ul>")

    for source in article.get("sources", []):
        url = source.get("url", "")

        if url.startswith("https://"):
            name = source.get("title", "Source")

            content.append(
                f'<li><a href="{esc(url)}" '
                f'rel="nofollow">{esc(name)}</a></li>'
            )

    content.append("</ul>")

    if article.get("verification_method"):
        content.append(
            f'<p><small>{esc(article["verification_method"])}</small></p>'
        )

    content.append(
        f'<p><a href="{esc(SITE + "/" + slug + ".html")}">'
        'Read original article</a></p>'
    )

    labels = list(dict.fromkeys([
        "Trend Khabar 24x7",
        str(article.get("category") or "News"),
        str(article.get("country") or "India"),
        str(article.get("language") or "hi"),
        marker
    ]))

    payload = {
        "kind": "blogger#post",
        "title": title,
        "content": "\n".join(content),
        "labels": labels
    }

    response = session.post(
        API + "/posts",
        json=payload,
        timeout=60
    )

    if response.ok:
        published += 1
        existing.add(marker)
        print("Published:", title)
        print(response.json().get("url", ""))
    else:
        errors += 1
        print("Publish error:", response.status_code)

        if response.status_code in (401, 403, 429):
            break

    time.sleep(3)

print("Published:", published)
print("Skipped duplicates:", skipped)
print("Errors:", errors)

if errors:
    raise SystemExit(1)
