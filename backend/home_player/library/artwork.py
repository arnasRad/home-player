import ipaddress
import os
import socket
import tempfile
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImageReader


MAX_BYTES = 8 * 1024 * 1024


def https_url(value):
    if not isinstance(value, str) or not value or len(value) > 2048:
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme == "https" and parts.hostname and not parts.username and not parts.password:
            if parts.port in (None, 443) and not any(ch.isspace() or ord(ch) < 32 for ch in value):
                return value
    except ValueError:
        pass
    return None


def public_image_url(url):
    if not https_url(url):
        raise ValueError("Artwork needs a public HTTPS URL.")
    addresses = socket.getaddrinfo(urlsplit(url).hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(address[4][0]).is_global for address in addresses):
        raise ValueError("Artwork needs a public HTTPS URL.")
    return url


class PublicRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_image_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class PageImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = {}

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "meta":
            name = attributes.get("property") or attributes.get("name")
            value = attributes.get("content")
            if name in ("og:image", "og:image:secure_url", "twitter:image") and value:
                self.images.setdefault(name, value)


def open_public(url, accept):
    request = Request(public_image_url(url), headers={
        "User-Agent": "Home Player/1.0 (desktop media artwork cache)",
        "Accept": accept,
    })
    return build_opener(ProxyHandler({}), PublicRedirects()).open(request, timeout=6)


def download_artwork(directory, url):
    key = "source-" + sha256(url.encode()).hexdigest()
    existing = Path(directory) / "artwork" / (key + ".png")
    if existing.is_file():
        return str(existing)
    with open_public(url, "image/jpeg,image/png,image/webp,image/*;q=0.8") as response:
        if not response.headers.get_content_type().startswith("image/"):
            raise ValueError("The artwork URL did not return an image.")
        return cache_artwork(directory, response.read(MAX_BYTES + 1), key=key)


def download_page_artwork(directory, url):
    key = "page-" + sha256(url.encode()).hexdigest()
    existing = Path(directory) / "artwork" / (key + ".png")
    if existing.is_file():
        return str(existing)
    with open_public(url, "text/html") as response:
        if response.headers.get_content_type() != "text/html":
            raise ValueError("The source did not return a web page.")
        page = response.read(384 * 1024).decode("utf-8", errors="replace")
        base = response.geturl()
    parser = PageImages()
    parser.feed(page)
    for name in ("og:image:secure_url", "og:image", "twitter:image"):
        if image := parser.images.get(name):
            cached = download_artwork(directory, urljoin(base, image))
            try:
                os.link(cached, existing)
            except OSError:
                return cached
            return str(existing)
    raise ValueError("The source page did not provide artwork.")


def import_artwork(directory, path):
    with open(path, "rb") as source:
        return cache_artwork(directory, source.read(MAX_BYTES + 1))


def cache_artwork(directory, data, *, key=None):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Artwork must be an image under 8 MB.")
    folder = Path(directory) / "artwork"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / ((key or sha256(data).hexdigest()) + ".png")
    if target.is_file():
        return str(target)
    stream = QBuffer()
    stream.setData(QByteArray(data))
    stream.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(stream)
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 25_000_000:
        raise ValueError("The artwork is invalid or too large.")
    if max(size.width(), size.height()) > 1200:
        reader.setScaledSize(size.scaled(QSize(1200, 1200), Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise ValueError("The artwork could not be decoded.")
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".png", delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        if not image.save(str(temporary_path), "PNG"):
            raise OSError("The artwork could not be cached.")
        os.replace(temporary_path, target)
    finally:
        temporary_path.unlink(missing_ok=True)
    return str(target)
