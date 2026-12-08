"""Conservative public-page metadata. No redirects, login, media, or proxies."""
import http.client
import ipaddress
import json
import re
import time
from dataclasses import dataclass
import socket
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

AGENT = "LinkNotesBot"
MAX_BYTES = 256 * 1024
TRANSLATION_NETWORKS = tuple(ipaddress.ip_network(prefix) for prefix in ("64:ff9b::/96", "64:ff9b:1::/48"))


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip):
        super().__init__(host, timeout=4)
        self.address = ip

    def connect(self):
        raw = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def public_address(host):
    addresses = {record[4][0] for record in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not addresses:
        raise ValueError("No address")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback
                or ip.is_link_local or getattr(ip, "ipv4_mapped", None) is not None
                or getattr(ip, "sixtofour", None) or getattr(ip, "teredo", None)
                or any(ip in network for network in TRANSLATION_NETWORKS)):
            raise ValueError("Non-public address")
    return sorted(addresses)[0]


def read(host, address, path, types, deadline, *, binary=False):
    connection = PinnedHTTPS(host, address)
    try:
        connection.request("GET", path, headers={"User-Agent": AGENT, "Accept": ", ".join(types), "Accept-Encoding": "identity"})
        response = connection.getresponse()
        if response.status in {404, 410}:
            return None
        mime = response.headers.get_content_type()
        if response.status != 200 or mime not in types or response.headers.get("Content-Encoding", "identity") != "identity":
            raise ValueError("Unsupported response")
        content = bytearray()
        while len(content) <= MAX_BYTES:
            if time.monotonic() > deadline:
                raise TimeoutError("Metadata deadline")
            chunk = response.read1(min(8192, MAX_BYTES + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if binary:
            if len(content) > MAX_BYTES:
                raise ValueError("Image exceeds limit")
            return mime, bytes(content)
        return bytes(content[:MAX_BYTES]).decode("utf-8", errors="replace")
    finally:
        connection.close()


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}
        self.title = []
        self.in_title = False
        self.article = 0
        self.paragraph = None
        self.paragraphs = []
        self.body_paragraphs = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag in {"article", "main"}:
            self.article += 1
        if tag in {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside"}:
            self.hidden += 1
        if tag == "p" and not self.hidden:
            self.paragraph = []
        if tag == "meta":
            attrs = dict(attrs)
            name = (attrs.get("property") or attrs.get("name") or "").lower()
            content = attrs.get("content") or ""
            if name in {"og:title", "og:description", "description", "og:image"} and content.strip():
                self.values.setdefault(name, content.strip())

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

        if tag in {"article", "main"}:
            self.article = max(0, self.article - 1)
        if tag in {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "p" and self.paragraph is not None:
            text = " ".join("".join(self.paragraph).split())
            if self.article and len(text) >= 40:
                self.paragraphs.append(text)
            elif len(text) >= 100:
                self.body_paragraphs.append(text)
            self.paragraph = None

    def handle_data(self, value):
        if self.in_title:
            self.title.append(value)
        if self.paragraph is not None and not self.hidden:
            self.paragraph.append(value)


def website(url, include_image=True):
    parts = urlsplit(url)
    host = parts.hostname
    if parts.scheme != "https" or parts.port not in {None, 443} or not host or "." not in host or parts.username is not None:
        raise ValueError("Metadata requires public HTTPS on port 443")
    address = public_address(host)
    deadline = time.monotonic() + 12
    rules = read(host, address, "/robots.txt", {"text/plain"}, deadline)
    if rules is not None:
        policy = RobotFileParser()
        policy.parse(rules.splitlines())
        if not policy.can_fetch(AGENT, url) or policy.crawl_delay(AGENT) or policy.request_rate(AGENT):
            raise ValueError("Robots policy")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    html = read(host, address, path, {"text/html", "application/xhtml+xml"}, deadline)
    if not html:
        raise ValueError("No page")
    page = Metadata()
    page.feed(html)
    title = page.values.get("og:title", "".join(page.title).strip())[:200]
    description = page.values.get("og:description", page.values.get("description", ""))[:1500]
    if page.paragraphs:
        article = "\n\n".join(page.paragraphs)[:16000]
    else:
        article = "\n\n".join(page.body_paragraphs)[:16000] if len(page.body_paragraphs) >= 2 else ""
    if not title and not description and not article:
        raise ValueError("No metadata")
    image = page.values.get("og:image") if include_image else None
    thumbnail = None
    if image:
        try:
            target = urljoin(url, image)
            parsed = urlsplit(target)
            if parsed.scheme == "https" and parsed.hostname == host and parsed.port in {None, 443} and parsed.username is None:
                if rules is None or policy.can_fetch(AGENT, target):
                    thumbnail = safe_thumbnail(host, address, parsed.path + ("?" + parsed.query if parsed.query else ""), deadline)
        except ValueError:
            # Invalid optional metadata must not discard a valid page.
            pass
    return Extraction(title, description, article, "article" if article else "metadata", url, thumbnail)


@dataclass(frozen=True)
class Extraction:
    title: str
    description: str
    article: str
    source: str
    source_url: str
    thumbnail: tuple[str, bytes] | None = None


def safe_thumbnail(host, address, path, deadline):
    try:
        result = read(host, address, path, {"image/png", "image/jpeg", "image/webp"}, deadline, binary=True)
        if not result:
            return None
        mime, data = result
        png = data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR"
        jpeg = data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
        webp = data.startswith(b"RIFF") and data[8:12] == b"WEBP"
        if (mime == "image/png" and png) or (mime == "image/jpeg" and jpeg) or (mime == "image/webp" and webp):
            return result
    except (OSError, ValueError):
        pass
    return None


def youtube(url):
    parts = urlsplit(url)
    video = re.fullmatch(r"v=([A-Za-z0-9_-]{11})", parts.query)
    if parts.hostname != "www.youtube.com" or parts.path != "/watch" or not video:
        raise ValueError("Unsupported YouTube URL")
    host = "www.youtube.com"
    deadline = time.monotonic() + 12
    path = "/oembed?" + urlencode({"url": url, "format": "json"})
    raw = read(host, public_address(host), path, {"application/json"}, deadline)
    payload = json.loads(raw or "{}")
    title = payload.get("title") if isinstance(payload, dict) else None
    if not isinstance(title, str) or not title.strip():
        raise ValueError("No public YouTube title")
    # oEmbed describes the embed. It contains no transcript.
    thumbnail = None
    try:
        image_host = "i.ytimg.com"
        thumbnail = safe_thumbnail(image_host, public_address(image_host), f"/vi/{video[1]}/hqdefault.jpg", deadline)
    except (OSError, ValueError):
        pass
    return Extraction(title.strip()[:200], "", "", "metadata", url, thumbnail)


def extract(url, platform):
    if platform == "Web":
        return website(url)
    if platform == "YouTube":
        return youtube(url)
    raise ValueError("Platform requires an authorized source or manual caption")


def fetch_metadata(url):
    result = website(url, include_image=False)
    return result.title, result.description
