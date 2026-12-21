import io
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps, ImageFilter

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
OUTPUT = ROOT / "public" / "images"
OUTPUT.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "TrendKhabar24/1.0 (news image processing)",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}
MAX_DOWNLOAD = 25 * 1024 * 1024
MAX_PIXELS = 40_000_000
TARGET_WIDTH = 1600
TARGET_HEIGHT = 900

# Real-ESRGAN is optional at runtime. If its model cannot load, the original
# photo is retained at its native resolution; it is never replaced by another image.
UPSCALE = None
UPSCALE_ERROR = None


def load_upscaler():
    global UPSCALE, UPSCALE_ERROR
    try:
        import torch
        from realesrgan import RealESRGANer
        from basicsr.archs.rrdbnet_arch import RRDBNet

        model_path = ROOT / "weights" / "RealESRGAN_x2plus.pth"
        if not model_path.is_file():
            raise FileNotFoundError("Real-ESRGAN model weights are missing")
        model = RRDBNet(
            num_in_ch=3, num_out_ch=3, num_feat=64,
            num_block=23, num_grow_ch=32, scale=2
        )
        UPSCALE = RealESRGANer(
            scale=2, model_path=str(model_path), model=model,
            tile=256, tile_pad=10, pre_pad=0,
            half=False, device=torch.device("cpu")
        )
        print("Real-ESRGAN x2 CPU enhancement is ready.")
    except Exception as exc:
        UPSCALE = None
        UPSCALE_ERROR = str(exc)
        print("AI upscaler unavailable; original photo will be preserved:", exc)


def fetch(url):
    parsed = urllib.parse.urlsplit(str(url))
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Photo URL must use HTTPS")
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("Photo exceeds download size limit")
    return data


def source_photo(article):
    """Only use photo URLs supplied by the article's own Google News RSS feed."""
    ref = article.get("trend_image_reference") or {}
    if not isinstance(ref, dict):
        return []

    urls = []
    primary = ref.get("url", "")
    if isinstance(primary, str) and primary.strip():
        urls.append(primary.strip())

    related = ref.get("related", [])
    if isinstance(related, list):
        for item in related:
            if isinstance(item, dict):
                url = item.get("url", "")
                if isinstance(url, str) and url.strip():
                    urls.append(url.strip())

    # De-duplicate while preserving the source feed's order.
    return list(dict.fromkeys(urls))


def upscale_photo(image):
    if UPSCALE is None:
        return image, False
    # Do not upscale already-large images; avoid needless AI processing.
    if image.width >= 1400 and image.height >= 800:
        return image, False
    import numpy as np
    import cv2

    rgb = image.convert("RGB")
    arr = np.array(rgb)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    enhanced, _ = UPSCALE.enhance(bgr, outscale=2)
    enhanced = cv2.cvtColor(enhanced, cv2.COLOR_BGR2RGB)
    result = Image.fromarray(enhanced)
    # Keep output within a practical 1600x900 canvas without enlarging further.
    result.thumbnail((TARGET_WIDTH, TARGET_HEIGHT), Image.Resampling.LANCZOS)
    return result, True


def save_news_photo(data, slug, article):
    with Image.open(io.BytesIO(data)) as raw:
        if raw.width * raw.height > MAX_PIXELS:
            raise ValueError("Photo pixel count exceeds safety limit")
        original = ImageOps.exif_transpose(raw).convert("RGB")
        original_size = original.size

        processed, ai_used = upscale_photo(original)

        # Preserve aspect ratio. Do not crop away event details.
        processed.thumbnail((TARGET_WIDTH, TARGET_HEIGHT), Image.Resampling.LANCZOS)
        filename = slug + ".jpg"
        destination = OUTPUT / filename
        processed.save(destination, "JPEG", quality=94, subsampling=0, optimize=True)

        ref = article.get("trend_image_reference") or {}
        return {
            "path": "images/" + filename,
            "image_version": 18,
            "alt": str(article.get("title", "समाचार फोटो"))[:250],
            "source": ref.get("source", "") if isinstance(ref, dict) else "",
            "author": "मूल समाचार फ़ीड",
            "license": "",
            "license_url": "",
            "fallback": False,
            "generated": False,
            "graphic": False,
            "modified": bool(ai_used or processed.size != original_size),
            "ai_enhanced": bool(ai_used),
            "original_width": original_size[0],
            "original_height": original_size[1],
            "output_width": processed.width,
            "output_height": processed.height,
        }


def main():
    load_upscaler()
    processed_count = 0
    no_photo_count = 0
    errors = 0
    already_ok = 0

    for path in sorted(CONTENT.glob("*.json")):
        try:
            article = json.loads(path.read_text(encoding="utf-8"))
            if not article.get("published"):
                continue

            existing = article.get("image", {})
            if isinstance(existing, dict):
                existing_path = existing.get("path", "")
                if (
                    existing.get("image_version") == 18
                    and existing_path.startswith("images/")
                    and (ROOT / "public" / existing_path).is_file()
                ):
                    already_ok += 1
                    continue

            urls = source_photo(article)
            if not urls:
                # Do not manufacture or search for a replacement photo.
                article["image"] = {}
                no_photo_count += 1
                print("No source-feed photo; leaving blank:", article.get("title", path.name))
            else:
                saved = False
                last_error = None
                for url in urls:
                    try:
                        saved_image = save_news_photo(fetch(url), article["slug"], article)
                        article["image"] = saved_image
                        processed_count += 1
                        saved = True
                        print(
                            "Source-feed photo saved:",
                            article.get("title", path.name),
                            "| AI enhanced:", saved_image["ai_enhanced"],
                            "|", saved_image["output_width"], "x", saved_image["output_height"]
                        )
                        break
                    except Exception as exc:
                        last_error = exc
                if not saved:
                    article["image"] = {}
                    no_photo_count += 1
                    print("Feed photo could not be used; leaving blank:", last_error)

            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(article, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)

        except Exception as exc:
            errors += 1
            print("Image processing error:", path.name, exc)

    print("=" * 45)
    print("TREND KHABAR 24 PHOTO REPORT")
    print("Photos processed:", processed_count)
    print("No usable feed photo:", no_photo_count)
    print("Already processed:", already_ok)
    print("Errors:", errors)
    print("AI upscaler:", "available" if UPSCALE is not None else "unavailable (original retained)")
    if UPSCALE_ERROR:
        print("AI status:", UPSCALE_ERROR)
    print("=" * 45)


if __name__ == "__main__":
    main()
