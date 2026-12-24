"""Bounded public-page fetcher with validated DNS and pinned outbound sockets."""
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPSConnection
import json
import re
import zlib
import ipaddress
import socket
import ssl
from urllib.parse import urljoin, urlsplit, urlunsplit

MAX_BYTES = 2_000_000
MAX_REDIRECTS = 3
TIMEOUT = 6


class _VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "svg", "template"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "svg", "template"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


def _oracle_job_id(url: str) -> str | None:
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if host not in {"careers.oracle.com", "eeho.fa.us2.oraclecloud.com"}:
        return None
    match = re.fullmatch(r"/(?:en/)?sites/jobsearch/job/(\d{4,})(?:/apply/[^/]+)?/?", parsed.path, re.I)
    return match.group(1) if match else None


def _oracle_listing_text(payload: str, expected_id: str) -> str | None:
    try:
        rows = json.loads(payload).get("items") or []
    except (TypeError, ValueError, AttributeError):
        return None
    row = next((item for item in rows if str(item.get("Id", "")) == expected_id), None)
    if not row:
        return None

    def visible(value: str | None) -> str:
        parser = _VisibleText()
        parser.feed(value or "")
        return " ".join(parser.parts)

    parts = [f"Company: Oracle", f"Job Title: {row.get('Title') or ''}",
             f"Job ID: {row.get('Id') or ''}", f"Location: {row.get('PrimaryLocation') or ''}",
             f"Posting Date: {row.get('ExternalPostedStartDate') or ''}"]
    for field in row.get("requisitionFlexFields") or []:
        prompt = str(field.get("Prompt") or field.get("Label") or "").strip().casefold()
        value = str(field.get("Value") or "").strip()
        if prompt in {"years", "experience", "years of experience"} and value:
            parts.append(f"Experience: {value}")
            break
    for label, key in (("Job Description", "ExternalDescriptionStr"),
                       ("Responsibilities", "ExternalResponsibilitiesStr"),
                       ("Qualifications", "ExternalQualificationsStr")):
        body = visible(row.get(key))
        if body:
            parts.append(f"{label}: {body}")
    return "\n".join(parts)


def _decode_response(content: bytes, content_encoding: str, charset: str) -> str:
    """Decode a bounded textual HTTP body without accepting binary payloads."""
    encoding = (content_encoding or "identity").strip().lower()
    if encoding in {"gzip", "x-gzip"}:
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    elif encoding == "deflate":
        decoder = zlib.decompressobj()
    elif encoding in {"", "identity"}:
        decoder = None
    else:
        raise ValueError("The public page used an unsupported content encoding")
    if decoder:
        content = decoder.decompress(content, MAX_BYTES + 1)
        if len(content) > MAX_BYTES or decoder.unconsumed_tail:
            raise ValueError("The decoded public page exceeds the 2 MB response limit")
        content += decoder.flush(MAX_BYTES + 1 - len(content))
        if len(content) > MAX_BYTES:
            raise ValueError("The decoded public page exceeds the 2 MB response limit")
    if b"\x00" in content:
        raise ValueError("The public page returned binary data instead of readable text")
    decoded = content.decode(charset, errors="replace")
    if decoded.count("\ufffd") > max(8, len(decoded) // 100):
        raise ValueError("The public page could not be decoded as readable text")
    return decoded


def _public_target(url: str) -> tuple[str, int, str, list[str]]:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Only public HTTP and HTTPS pages can be investigated")
    host = parsed.hostname.rstrip(".").lower()
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port not in {80, 443}:
        raise ValueError("Nonstandard web ports are blocked")
    try:
        literal = ipaddress.ip_address(host)
        addresses = [str(literal)]
    except ValueError:
        addresses = list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    if not addresses:
        raise ValueError("The public host could not be resolved")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
            raise ValueError("Private or reserved network addresses are blocked")
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    normalized = urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", parsed.query, ""))
    return host, port, path, addresses


class _PinnedHTTP(HTTPConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host, port, timeout=timeout)
        self.address = address

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), self.timeout)


class _PinnedHTTPS(HTTPSConnection):
    def __init__(self, host, port, address, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch_public_page(url: str) -> dict:
    current = url
    try:
        oracle_id = _oracle_job_id(url)
        if oracle_id:
            api_url = ("https://eeho.fa.us2.oraclecloud.com/hcmRestApi/resources/latest/"
                       "recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder="
                       f"ById%3BId%3D{oracle_id}%2CsiteNumber%3Djobsearch")
            api_result = fetch_public_page(api_url)
            if api_result.get("status") != "completed":
                return {**api_result, "final_url": url}
            listing_text = _oracle_listing_text(api_result.get("text", ""), oracle_id)
            if not listing_text:
                return {"status": "unavailable", "error": "Oracle returned no published requisition matching the submitted job ID",
                        "final_url": url, "text": ""}
            return {**api_result, "final_url": url, "source_url": api_url, "text": listing_text[:30_000]}
        for redirect_count in range(MAX_REDIRECTS + 1):
            host, port, path, addresses = _public_target(current)
            secure = urlsplit(current).scheme == "https"
            connection_type = _PinnedHTTPS if secure else _PinnedHTTP
            connection = connection_type(host, port, addresses[0], TIMEOUT)
            try:
                accept = "application/json" if "/hcmRestApi/resources/" in path else "text/html,text/plain"
                connection.request("GET", path, headers={"User-Agent": "JobShieldAI-Research/1.0", "Accept": accept, "Accept-Encoding": "identity"})
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    response.read(1024)
                    if not location or redirect_count >= MAX_REDIRECTS:
                        raise ValueError("The page redirect chain could not be followed safely")
                    current = urljoin(current, location)
                    continue
                if response.status < 200 or response.status >= 300:
                    raise ValueError(f"The page returned HTTP {response.status}")
                content_type = (response.getheader("Content-Type") or "").lower()
                if not any(kind in content_type for kind in ("text/html", "application/xhtml+xml", "text/plain", "application/json")):
                    raise ValueError("The public URL did not return a readable text page")
                length = response.getheader("Content-Length")
                if length and int(length) > MAX_BYTES:
                    raise ValueError("The public page exceeds the 2 MB response limit")
                content = response.read(MAX_BYTES + 1)
                if len(content) > MAX_BYTES:
                    raise ValueError("The public page exceeds the 2 MB response limit")
                charset = response.headers.get_content_charset() or "utf-8"
                raw_text = _decode_response(content, response.getheader("Content-Encoding", ""), charset)
                if "html" in content_type or "xhtml" in content_type:
                    parser = _VisibleText()
                    parser.feed(raw_text)
                    text = " ".join(parser.parts)
                else:
                    text = raw_text
                return {"status": "completed", "final_url": current, "hostname": host, "content_type": content_type,
                        "text": text[:30_000], "bytes_read": len(content), "redirects": redirect_count}
            finally:
                connection.close()
        raise ValueError("The page could not be reached within the redirect limit")
    except (OSError, ssl.SSLError, ValueError, UnicodeError, socket.gaierror, zlib.error) as error:
        return {"status": "unavailable", "error": str(error)[:240], "final_url": current, "text": ""}
