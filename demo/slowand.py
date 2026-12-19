"""Only admit verified Slowand detail pages, one row per Cafe24 product."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from store import ERRORS, Page, clean

ROOT = "https://m.slowand.com"


class Description(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.depth = 0
        self.skip = False
        self.parts = []
        self.feed(body)

    def handle_starttag(self, tag, attrs):
        if tag == "div" and (self.depth or dict(attrs).get("id") == "prdDetailContent"):
            self.depth += 1
        if tag in ("style", "script"):
            self.skip = True

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1
        if tag in ("style", "script"):
            self.skip = False

    def handle_data(self, text):
        if self.depth and not self.skip:
            self.parts.append(text)


def parse_detail(number, body):
    page = Page(body)
    meta = page.meta
    if meta.get("og:type") != "product" or meta.get("product:productId") != number:
        return None
    title = clean(meta.get("og:title"))
    amount = meta.get("product:sale_price:amount") or meta.get(
        "product:price:amount", ""
    )
    if not title or not amount.isdigit() or meta.get("product:price:currency") != "KRW":
        return None
    variants = []
    for group in page.products:
        if group.get("@type") != "ProductGroup" or not str(
            group.get("productGroupID")
        ).endswith("_" + number):
            continue
        for variant in group.get("hasVariant", []):
            offer = variant.get("offers") or {}
            name = clean(variant.get("name")).removeprefix(title).strip()
            if name:
                variants.append(
                    {
                        "name": name,
                        "stock": offer.get("availability", "").split("/")[-1],
                        "price": offer.get("price"),
                    }
                )
    available = [v["name"] for v in variants if v["stock"] == "InStock"]
    text = clean(" ".join(Description(body).parts))[:800]
    if available:
        text = "재고 표시 옵션: " + ", ".join(available) + "\n" + text
    image = meta.get("og:image", "")
    return {
        "id": number,
        "name": title,
        "price": f"{int(amount):,}원",
        "url": f"{ROOT}/product/detail.html?product_no={number}",
        "image": image if image.startswith(ROOT + "/web/product/") else "",
        "description": text,
        "variants": variants,
        "sold_out": bool(variants)
        and all(v["stock"] == "OutOfStock" for v in variants),
        "collected_at": datetime.now(UTC).isoformat(),
    }


def collect(base, body, read):
    path = urlsplit(base)
    query = parse_qs(path.query)
    match = re.match(r"/product/[^/]+/(\d+)(?:/|$)", path.path)
    number = match[1] if match else query.get("product_no", [""])[0]
    if number.isdigit():
        ids = [number]
    else:
        ids = list(dict.fromkeys(re.findall(r'id="anchorBoxId_(\d+)"', body)))

    def detail(pid):
        try:
            content = (
                body
                if pid == number
                else read(f"{ROOT}/product/detail.html?product_no={pid}")[1]
            )
            return parse_detail(pid, content) if content else None
        except ERRORS:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        products = [item for item in pool.map(detail, ids) if item]
    if not products:
        raise ValueError(
            "공개 상품 상세 정보를 확인할 수 없습니다. 상품 목록 주소를 확인해 주세요."
        )
    return {"host": "m.slowand.com", "products": products, "attempted": len(ids)}
