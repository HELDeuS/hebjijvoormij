import io
import ipaddress
import os
import re
import socket
from urllib.parse import urljoin, urlparse

import requests

IMAGES_DIR = os.path.join(os.path.dirname(__file__), "static", "tool_images")
MAX_IMAGE_BYTES = 5 * 1024 * 1024
DOWNLOAD_TIMEOUT = 15
IMAGE_SEARCH_TIMEOUT = 10
TAVILY_TIMEOUT = 20
OPENVERSE_IMAGES_URL = "https://api.openverse.org/v1/images/"
TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def _log(message):
    """Logt direct naar stdout met flush, zodat regels meteen in
    journalctl verschijnen (stdout is onder systemd gebufferd)."""
    print(message, flush=True)


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def _url_is_safe(image_url):
    """Alleen http(s)-URLs op publieke adressen; voorkomt dat de server
    via de URL-functie interne netwerkadressen kan opvragen (SSRF)."""
    try:
        parsed = urlparse(image_url)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


def image_search_query(name, brand, model):
    return " ".join(
        part.strip() for part in (brand, model, name) if part and part.strip()
    )


def _clean_text(value, max_length=300):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    return value if len(value) <= max_length else ""


def _safe_public_url(value, https_only=False):
    url = _clean_text(value, 2048)
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    schemes = ("https",) if https_only else ("http", "https")
    if parsed.scheme not in schemes or not parsed.hostname:
        return ""
    return url if _url_is_safe(url) else ""


def suggest_image(query):
    query = _clean_text(query, 500)
    if not query:
        return None
    try:
        response = requests.get(
            OPENVERSE_IMAGES_URL,
            params={"q": query, "license": "cc0,pdm", "page_size": 5},
            headers={**HEADERS, "Accept": "application/json"},
            timeout=IMAGE_SEARCH_TIMEOUT,
            allow_redirects=False,
        )
        response.raise_for_status()
        results = response.json().get("results", [])
    except requests.RequestException as exc:
        status = (
            exc.response.status_code
            if exc.response is not None
            else type(exc).__name__
        )
        _log(f"plaatjes: Openverse zoeken faalde ({status})")
        return None
    except (ValueError, AttributeError) as exc:
        _log(f"plaatjes: Openverse response ongeldig ({type(exc).__name__})")
        return None
    if not isinstance(results, list):
        _log("plaatjes: Openverse gaf een ongeldige resultatenlijst")
        return None
    if not results:
        _log("plaatjes: Openverse gaf 0 resultaten")
        return None

    for result in results:
        if not isinstance(result, dict):
            continue
        license_name = _clean_text(result.get("license"), 20).lower()
        if license_name not in ("cc0", "pdm"):
            continue
        image_url = _safe_public_url(result.get("url"))
        thumbnail = result.get("thumbnail")
        if isinstance(thumbnail, str) and thumbnail.startswith("/"):
            thumbnail = urljoin(OPENVERSE_IMAGES_URL, thumbnail)
        preview_url = _safe_public_url(thumbnail, https_only=True)
        if not preview_url:
            preview_url = _safe_public_url(image_url, https_only=True)
        if not image_url or not preview_url:
            continue
        source = _clean_text(result.get("source"), 100) or "Openverse"
        return {
            "query": query,
            "image_url": image_url,
            "preview_url": preview_url,
            "title": _clean_text(result.get("title"), 300)
            or f"Afbeelding via {source}",
            "creator": _clean_text(result.get("creator"), 200),
            "license": license_name.upper(),
            "license_version": _clean_text(result.get("license_version"), 20),
            "source": source,
            "source_url": _safe_public_url(result.get("foreign_landing_url")),
            "license_note": (
                "Openverse vermeldt de licentie, maar controleert de "
                "licentiestatus niet."
            ),
        }
    _log("plaatjes: Openverse resultaten onbruikbaar na licentie-/URL-controle")
    return None


def tavily_image_search_configured():
    return bool(os.environ.get("TAVILY_API_KEY", "").strip())


def suggest_tavily_image(query):
    query = _clean_text(query, 400)
    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not query:
        return None
    if not api_key:
        _log("plaatjes: Tavily fallback overgeslagen (API-sleutel ontbreekt)")
        return None
    payload = {
        "query": query,
        "search_depth": "basic",
        "max_results": 5,
        "include_answer": False,
        "include_raw_content": False,
        "include_images": True,
        "include_image_descriptions": True,
        "safe_search": True,
    }
    try:
        response = requests.post(
            TAVILY_SEARCH_URL,
            json=payload,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=TAVILY_TIMEOUT,
            allow_redirects=False,
        )
        response.raise_for_status()
        results = response.json().get("results", [])
    except requests.RequestException as exc:
        status = (
            exc.response.status_code
            if exc.response is not None
            else type(exc).__name__
        )
        _log(f"plaatjes: Tavily zoeken faalde ({status})")
        return None
    except (ValueError, AttributeError) as exc:
        _log(f"plaatjes: Tavily response ongeldig ({type(exc).__name__})")
        return None
    if not isinstance(results, list):
        _log("plaatjes: Tavily gaf een ongeldige resultatenlijst")
        return None
    if not results:
        _log("plaatjes: Tavily gaf 0 resultaten")
        return None

    for result in results:
        if not isinstance(result, dict):
            continue
        source_url = _safe_public_url(result.get("url"))
        images = result.get("images") or []
        if not source_url or not isinstance(images, list):
            continue
        source = urlparse(source_url).hostname or "Web"
        for image in images:
            if isinstance(image, str):
                image_url = image
                description = ""
            elif isinstance(image, dict):
                image_url = image.get("url")
                description = image.get("description")
            else:
                continue
            image_url = _safe_public_url(image_url)
            preview_url = _safe_public_url(image_url, https_only=True)
            if not image_url or not preview_url:
                continue
            title = _clean_text(description, 300)
            if not title:
                title = _clean_text(result.get("title"), 300)
            return {
                "query": query,
                "image_url": image_url,
                "preview_url": preview_url,
                "title": title or f"Afbeelding via {source}",
                "creator": "",
                "license": "Rechten onbekend",
                "license_version": "",
                "source": source,
                "source_url": source_url,
                "license_note": (
                    "Externe webafbeelding via Tavily; licentie en "
                    "gebruiksrechten zijn niet geverifieerd. Controleer de bron "
                    "en de voorwaarden van de uitgever voordat je het plaatje "
                    "gebruikt."
                ),
            }
    _log("plaatjes: Tavily resultaten onbruikbaar na URL-controle")
    return None


def download_image(image_url, tool_id):
    """Downloadt een afbeelding van een URL naar static/tool_images en
    geeft het relatieve pad terug, of None bij mislukking. Het bestand
    wordt gevalideerd op type (jpg, png, webp, gif), afmetingen
    (minimaal 200x200) en grootte (max. 5 MB) en op de server bewaard."""
    if not _url_is_safe(image_url):
        _log(f"plaatjes: url geweigerd (intern of ongeldig adres): {image_url}")
        return None
    try:
        response = requests.get(
            image_url,
            headers=HEADERS,
            timeout=DOWNLOAD_TIMEOUT,
            allow_redirects=False,
        )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        extensions = {
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/webp": ".webp",
            "image/gif": ".gif",
        }
        if content_type not in extensions:
            _log(f"plaatjes: url {image_url} heeft onbekend type {content_type}")
            return None
        data = response.content
        if not data or len(data) > MAX_IMAGE_BYTES:
            _log(f"plaatjes: url {image_url} is leeg of te groot")
            return None
        try:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as img:
                if img.width < 200 or img.height < 200:
                    _log(f"plaatjes: url {image_url} is te klein ({img.width}x{img.height})")
                    return None
        except Exception:
            _log(f"plaatjes: url {image_url} is geen geldige afbeelding")
            return None
        os.makedirs(IMAGES_DIR, exist_ok=True)
        filename = f"tool_{tool_id}{extensions[content_type]}"
        for old in os.listdir(IMAGES_DIR):
            if old.startswith(f"tool_{tool_id}."):
                os.remove(os.path.join(IMAGES_DIR, old))
        with open(os.path.join(IMAGES_DIR, filename), "wb") as f:
            f.write(data)
        return f"tool_images/{filename}"
    except requests.RequestException as exc:
        _log(f"plaatjes: download van {image_url} faalde: {exc}")
        return None


def upload_image(file_storage, tool_id):
    """Slaat een geüpload afbeeldingsbestand op naar static/tool_images en
    geeft het relatieve pad terug, of None bij een ongeldig bestand."""
    if not file_storage or not file_storage.filename:
        return None
    content_type = file_storage.content_type or ""
    extensions = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    if content_type not in extensions:
        return None
    data = file_storage.read()
    if not data or len(data) > MAX_IMAGE_BYTES:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as img:
            if img.width < 200 or img.height < 200:
                return None
    except Exception:
        return None
    os.makedirs(IMAGES_DIR, exist_ok=True)
    filename = f"tool_{tool_id}{extensions[content_type]}"
    for old in os.listdir(IMAGES_DIR):
        if old.startswith(f"tool_{tool_id}."):
            os.remove(os.path.join(IMAGES_DIR, old))
    with open(os.path.join(IMAGES_DIR, filename), "wb") as f:
        f.write(data)
    return f"tool_images/{filename}"
