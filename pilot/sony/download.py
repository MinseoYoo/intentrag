"""Resumable, byte-checked downloads for the fixed Electronics release."""

import hashlib
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REVISION = "2b6d039ed471f2ba5fd2acb718bf33b0a7e5598e"
BASE = f"https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/{REVISION}/raw/"
FILES = {
    "meta": (
        "meta_categories/meta_Electronics.jsonl",
        5246144134,
        "5eb4dabd539586c49654297319ef178b62a2fe8e43108376feda125f04455d93",
    ),
    "reviews": (
        "review_categories/Electronics.jsonl",
        22616233652,
        "bf11cf9c94c23ead7d3ffb174d18231fad8fcd76e72ad167f538a5599a38de8e",
    ),
}
CHUNK = 64 * 1024**2


def fetch(root, name):
    path, size, expected = FILES[name]
    dest = root / (name + ".jsonl")
    if dest.exists():
        with dest.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError(dest)
        return
    part = root / (name + ".partial")
    start = part.stat().st_size if part.exists() else 0
    if start != size and start % CHUNK:
        raise ValueError("incomplete local write")

    def get(offset):
        length = min(CHUNK, size - offset)
        tmp = root / f"{name}.{offset}.chunk"
        if not tmp.exists() or tmp.stat().st_size != length:
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--retry",
                    "4",
                    "--max-time",
                    "180",
                    "--range",
                    f"{offset}-{offset + length - 1}",
                    "--max-filesize",
                    str(length),
                    BASE + path,
                    "-o",
                    str(tmp),
                ],
                check=True,
            )
        if tmp.stat().st_size != length:
            raise ValueError(tmp)
        return tmp

    with ThreadPoolExecutor(4) as pool, part.open("ab") as f:
        for batch in range(start, size, 8 * CHUNK):
            for tmp in pool.map(get, range(batch, min(size, batch + 8 * CHUNK), CHUNK)):
                f.write(tmp.read_bytes())
                f.flush()
                tmp.unlink()
            print(name, f.tell(), size, flush=True)
    with part.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(part)
    part.rename(dest)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for key in FILES:
        fetch(folder, key)
