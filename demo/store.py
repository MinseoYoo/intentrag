"""Bounded public storefront import for the local chat demo."""

import html
import ipaddress
import json
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

LIMIT = 100
AGENT = "IntentRAGDemo"
ERRORS = (OSError, HTTPException, ValueError, UnicodeError)


def check(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.port not in (None, 443)
    ):
        raise ValueError("공개 HTTPS 쇼핑몰 주소를 입력해 주세요.")
    if parsed.username is not None or "\\" in url or any(c.isspace() for c in url):
        raise ValueError("주소 형식을 확인해 주세요.")
    return parsed


def fetch(url):
    parsed = check(url)
    host = parsed.hostname.encode("idna").decode()
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in addresses]
    if not ips or any(
        not ip.is_global or ip.is_multicast or ip.is_reserved for ip in ips
    ):
        raise ValueError("공개 인터넷 주소만 사용할 수 있습니다.")
    ip = next((a for a in ips if a.version == 4), ips[0])
    conn = HTTPSConnection(host, timeout=6)
    # Pin the validated destination while retaining TLS hostname verification.
    conn._create_connection = lambda *args: socket.create_connection((str(ip), 443), 6)
    try:
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        from urllib.parse import quote

        conn.request(
            "GET", quote(path, safe="/?&=%:;+,$@~"), headers={"User-Agent": AGENT}
        )
        response = conn.getresponse()
        if response.status in (301, 302, 303, 307, 308):
            return response.status, response.getheader("Location", "")
        if response.status != 200:
            return response.status, ""
        body = response.read(4_000_001)
        if len(body) > 4_000_000:
            raise ValueError("페이지 크기가 수집 한도를 초과했습니다.")
        return 200, body.decode("utf-8-sig", errors="replace")
    finally:
        conn.close()


def clean(value):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", str(value or ""))).split())


def objects(data):
    if isinstance(data, list):
        for child in data:
            yield from objects(child)
    elif isinstance(data, dict):
        yield data
        for key in ("@graph", "itemListElement", "item", "mainEntity", "hasVariant"):
            if key in data:
                yield from objects(data[key])


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.links = []
        self.products = []
        self.meta = {}
        self.script = False
        self.card = None
        self.price = False
        self.feed(body)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if tag == "script":
            self.script = "ld+json" in (a.get("type") or "")
        if tag == "meta":
            self.meta[a.get("property") or a.get("name")] = a.get("content")
        if tag == "article" and "product_pod" in classes:
            self.card = {}
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
            if self.card is not None and a.get("title"):
                self.card.update(name=a["title"], url=a["href"])
        if "price_color" in classes:
            self.price = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.script = False
        if tag == "p":
            self.price = False
        if tag == "article" and self.card is not None:
            self.products.append(self.card)
            self.card = None

    def handle_data(self, text):
        if self.price and self.card is not None:
            self.card["offers"] = {"price": text}
        if self.script:
            try:
                for item in objects(json.loads(text)):
                    if "Product" in str(item.get("@type", "")) and item.get("name"):
                        self.products.append(item)
            except (ValueError, RecursionError):
                pass


def import_store(url):
    if "://" not in url:
        url = "https://" + url
    host = check(url).hostname
    if host == "m.slowand.com" and urlsplit(url).path in ("", "/", "/index.html"):
        from sync import snapshot

        return snapshot()
    root = f"https://{host}"
    status, rules = fetch(root + "/robots.txt")
    if status not in (200, 404, 410):
        raise ValueError("사이트의 수집 허용 범위를 확인할 수 없습니다.")
    robots = RobotFileParser()
    robots.parse(rules.splitlines())
    deadline = time.monotonic() + 40

    def local(base, link):
        if not isinstance(link, str):
            return None
        try:
            target = urldefrag(urljoin(base, link)).url
            if check(target).hostname == host:
                return target
        except ValueError:
            pass
        return None

    def read(target):
        for _ in range(4):
            if (
                not target
                or time.monotonic() > deadline
                or not robots.can_fetch(AGENT, target)
            ):
                break
            status, data = fetch(target)
            if status == 200:
                return target, data
            if status not in (301, 302, 303, 307, 308):
                break
            target = local(target, data)
        return None, ""

    base, body = read(url)
    if not body:
        raise ValueError(
            "페이지를 읽지 못했습니다. 리디렉션 후의 실제 쇼핑몰 주소를 입력해 주세요."
        )
    if host == "m.slowand.com":
        from slowand import collect

        return collect(base, body, read)
    products = {}

    def add(source, item):
        name = clean(item.get("name"))[:180]
        offer = item.get("offers") or {}
        if isinstance(offer, list):
            offer = offer[0] if offer else {}
        if not isinstance(offer, dict):
            offer = {}
        link = local(source, item.get("url") or offer.get("url") or source)
        if not name or not link or len(products) >= LIMIT:
            return
        price = offer.get("price", offer.get("lowPrice"))
        price = (
            clean(f"{price} {offer.get('priceCurrency') or ''}")
            if price is not None
            else ""
        )
        desc = clean(item.get("description"))[:1200]
        if link not in products or len(desc) > len(products[link]["description"]):
            products[link] = {
                "name": name,
                "url": link,
                "price": price[:60],
                "description": desc,
            }

    def parse(source, content):
        page = Page(content)
        meta = page.meta
        if "product" in str(meta.get("og:type")) and not page.products:
            page.products.append(
                {
                    "name": meta.get("og:title"),
                    "description": meta.get("og:description"),
                    "offers": {
                        "price": meta.get("product:price:amount"),
                        "priceCurrency": meta.get("product:price:currency"),
                    },
                }
            )
        for item in page.products:
            add(source, item)
        return [target for link in page.links if (target := local(source, link))]

    links = parse(base, body)
    if "shopify" in body.lower() or any("/products/" in link for link in links):
        try:
            _, feed = read(root + "/products.json?limit=100")
            for item in json.loads(feed).get("products", []):
                if not isinstance(item, dict) or not item.get("handle"):
                    continue
                prices = [
                    float(v["price"])
                    for v in item.get("variants", [])
                    if isinstance(v, dict) and v.get("price")
                ]
                add(
                    root,
                    {
                        "name": item.get("title"),
                        "url": "/products/" + item["handle"],
                        "description": item.get("body_html"),
                        "offers": {
                            "lowPrice": f"{min(prices):g}부터" if prices else None
                        },
                    },
                )
        except ERRORS:
            pass

    pages = list(
        dict.fromkeys(
            link
            for link in links
            if re.search(r"page[-=]\d+|/collections/|/category/", link)
        )
    )[:3]

    def optional(target):
        try:
            return read(target)
        except ERRORS:
            return None, ""

    with ThreadPoolExecutor(max_workers=3) as pool:
        for source, content in pool.map(optional, pages):
            if content:
                links.extend(parse(source, content))
        details = [url for url, p in products.items() if not p["description"]]
        details.extend(
            link
            for link in links
            if re.search(
                r"/(products?|item|goods|dp|p)/|goodsNo=|product_no=",
                link,
                re.IGNORECASE,
            )
            and link not in products
        )
        for source, content in pool.map(optional, list(dict.fromkeys(details))[:18]):
            if content:
                parse(source, content)
    if not products:
        raise ValueError(
            "공개 상품 정보를 찾지 못했습니다. 상품 목록이나 상세 페이지 주소를 시도해 주세요."
        )
    return {"host": host, "products": list(products.values())}
