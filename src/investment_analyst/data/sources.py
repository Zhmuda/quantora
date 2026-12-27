"""Public RSS/Atom feeds. Resolve once and pin the validated address for TLS."""

import ipaddress
import re
import socket
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx


def endpoint(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "https"
        or parts.netloc.lower() != host
        or "." not in host
        or not re.fullmatch(r"[a-z0-9.-]+", host)
        or parts.fragment
        or parts.query
    ):
        raise ValueError("Нужен публичный HTTPS-адрес без параметров, порта и пароля")
    addresses = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    for item in addresses:
        ip = ipaddress.ip_address(item[4][0])
        if not ip.is_global or ip.is_multicast:
            raise ValueError("Разрешены только публичные адреса")
    return host, addresses[0][4][0]


def read(url):
    host, ip = endpoint(url)
    body = bytearray()
    with (
        httpx.Client(trust_env=False) as client,
        client.stream(
            "GET",
            httpx.URL(url).copy_with(host=ip),
            headers={"Host": host, "Accept-Encoding": "identity"},
            extensions={"sni_hostname": host},
            timeout=10,
        ) as response,
    ):
        response.raise_for_status()
        if response.headers.get("content-encoding", "identity") != "identity":
            raise ValueError()
        for chunk in response.iter_raw():
            body.extend(chunk)
            if len(body) > 2_000_000:
                raise ValueError()
    return parse(body, host)


def parse(body, host):
    if b"<!DOCTYPE" in body.upper() or b"\x00" in body:
        raise ValueError()
    root = ElementTree.fromstring(body)
    rows = []
    for item in (root.findall(".//{*}item") or root.findall(".//{*}entry"))[:100]:
        title = item.findtext("{*}title")
        link = item.find("{*}link")
        raw = item.findtext("{*}pubDate") or item.findtext("{*}published") or item.findtext("{*}updated")
        if not title or link is None or not raw:
            continue
        try:
            date = datetime.fromisoformat(raw) if "T" in raw[:12] else parsedate_to_datetime(raw)
            url = (link.get("href") or link.text or "").strip()
            if date.tzinfo and url.startswith("https://") and urlsplit(url).hostname:
                rows.append(dict(title=title, date=date.isoformat(), url=url, source=host))
        except (ValueError, TypeError, OverflowError):
            continue
    if not rows:
        raise ValueError("Нет датированных публикаций")
    return rows
