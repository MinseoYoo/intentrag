"""Build a resumable snapshot of Slowand's public all-products listing."""

import fcntl
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.robotparser import RobotFileParser

from slowand import ROOT, parse_detail
from store import AGENT, ERRORS, fetch

OUT = Path(__file__).resolve().parents[1] / "runs/slowand"
CACHE = OUT / "items"


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def sync():
    CACHE.mkdir(parents=True, exist_ok=True)
    status, body = fetch(ROOT + "/robots.txt")
    if status != 200:
        raise ValueError("Cannot verify robots.txt")
    robots = RobotFileParser()
    robots.parse(body.splitlines())

    def get(path):
        url = ROOT + path
        if not robots.can_fetch(AGENT, url):
            raise ValueError("Disallowed path")
        for attempt in range(3):
            try:
                code, body = fetch(url)
                if code == 200:
                    return body
                if code in (403, 404, 410):
                    break
            except ERRORS:
                pass
            time.sleep(2**attempt)
        return ""

    def listing(page):
        return get(f"/product/list.html?cate_no=534&page={page}")

    first = listing(1)
    last = max(map(int, re.findall(r"cate_no=534&page=(\d+)", first)))
    if not 1 <= last <= 500:
        raise ValueError("Unexpected page count")

    def detail(pid):
        file = CACHE / f"{pid}.json"
        if file.exists() and time.time() - file.stat().st_mtime < 3600:
            return json.loads(file.read_text())
        body = get(f"/product/detail.html?product_no={pid}")
        item = parse_detail(pid, body) if body else None
        if item:
            save(file, item)
        return item

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = {}
        for page, body in enumerate([first, *pool.map(listing, range(2, last + 1))], 1):
            found = re.findall(r'id="anchorBoxId_(\d+)"', body)
            if not found:
                raise ValueError(f"Missing page {page}")
            ids.update(dict.fromkeys(found))
        print(last, len(ids), flush=True)
        items, failed = [], []
        for i, (pid, item) in enumerate(zip(ids, pool.map(detail, ids)), 1):
            if item:
                items.append(item)
            else:
                failed.append(pid)
            if i % 100 == 0:
                print(i, len(failed), flush=True)
        if not items:
            raise ValueError("Empty catalog")
        save(
            OUT / "all.json",
            {
                "host": "m.slowand.com",
                "products": items,
                "attempted": len(ids),
                "pages": last,
                "failed": failed,
                "updated": int(time.time()),
            },
        )
        print(len(items), failed, flush=True)


def snapshot(refresh=False):
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "all.json"
    with (OUT / "sync.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if refresh or not target.exists():
            sync()
        return json.loads(target.read_text())


if __name__ == "__main__":
    snapshot(refresh=True)
