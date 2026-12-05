import os
import requests

response = requests.post(
    "https://oauth2.googleapis.com/token",
    data={
        "client_id": os.environ["BLOGGER_CLIENT_ID"],
        "client_secret": os.environ["BLOGGER_CLIENT_SECRET"],
        "refresh_token": os.environ["BLOGGER_REFRESH_TOKEN"],
        "grant_type": "refresh_token"
    },
    timeout=30
)
if not response.ok:
    print("OAuth error:", response.json().get("error"))
    print("Description:", response.json().get("error_description"))
response.raise_for_status()
token = response.json()["access_token"]

blog_id = os.environ["BLOGGER_BLOG_ID"]

response = requests.get(
    f"https://www.googleapis.com/blogger/v3/blogs/{blog_id}",
    headers={"Authorization": f"Bearer {token}"},
    timeout=30
)

response.raise_for_status()

print("Blogger connected successfully!")
print("Blog name:", response.json()["name"])
