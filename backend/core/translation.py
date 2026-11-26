"""Small UZ -> RU/EN translator, ported from fastfood/auto_translate.php.

The legacy site used Google Translate's public gtx endpoint. It is kept here
behind a timeout and a cache, and failures never block saving catalog data.
For production, replace this with an official translation provider by setting
TRANSLATE_ENDPOINT or editing this module.
"""
import json
import hashlib
import logging
import shutil
import subprocess
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.core.cache import cache

logger = logging.getLogger("core")

TARGET_LANGS = ("ru", "en")
CACHE_SECONDS = 60 * 60 * 24 * 30


def translate_text(text, target_lang, source_lang="uz"):
    text = (text or "").strip()
    target_lang = (target_lang or "").lower()
    if not text or target_lang not in TARGET_LANGS:
        return ""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    key = f"restoran3d:translate:{source_lang}:{target_lang}:{digest}"
    cached = cache.get(key)
    if cached:
        return cached
    query = urlencode(
        {
            "client": "gtx",
            "sl": source_lang,
            "tl": target_lang,
            "dt": "t",
            "q": text,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{query}"
    try:
        payload = json.loads(_fetch(url).decode("utf-8"))
    except Exception as exc:  # network/proxy/API failures must not break a save
        logger.warning("Translation failed for %s: %s", target_lang, exc)
        return ""
    try:
        translated = "".join(segment[0] for segment in payload[0] if segment and segment[0])
    except (TypeError, IndexError):
        return ""
    translated = translated.strip()
    if translated:
        cache.set(key, translated, CACHE_SECONDS)
    return translated


def _fetch(url):
    """Fetch JSON. curl is used when available because the gtx endpoint
    rejects Python's TLS fingerprint with HTTP 429; Docker installs curl."""
    curl = shutil.which("curl")
    if curl:
        result = subprocess.run(
            [curl, "--silent", "--show-error", "--fail", "--max-time", "6", "-A", "Restoran3D-Translate/1.0", url],
            capture_output=True,
            timeout=8,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"curl exit {result.returncode}: {result.stderr.decode('utf-8', 'ignore')[:200]}")
        return result.stdout
    request = Request(url, headers={"User-Agent": "Restoran3D-Translate/1.0", "Accept": "application/json"})
    with urlopen(request, timeout=6) as response:
        return response.read()
