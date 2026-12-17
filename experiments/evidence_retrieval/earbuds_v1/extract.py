"""Stream the pinned Electronics files once. Keep raw data under runs/ only."""

import hashlib
import json
import sys
from pathlib import Path

ids = set(Path(__file__).with_name("asins.txt").read_text().split())
out = Path("runs/earbuds")
out.mkdir(parents=True, exist_ok=True)
for name, digest in [
    ("reviews", "bf11cf9c94c23ead7d3ffb174d18231fad8fcd76e72ad167f538a5599a38de8e"),
    ("meta", "5eb4dabd539586c49654297319ef178b62a2fe8e43108376feda125f04455d93"),
]:
    h = hashlib.sha256()
    with (
        (Path(sys.argv[1]) / (name + ".jsonl")).open("rb") as src,
        (out / (name + ".jsonl")).open("wb") as dst,
    ):
        for line in src:
            h.update(line)
            if (
                line.rpartition(b'"parent_asin": "')[2][:10].decode("ascii", "ignore")
                in ids
            ) and json.loads(line)["parent_asin"] in ids:
                dst.write(line)
    if h.hexdigest() != digest:
        raise ValueError(name + " source checksum mismatch")
    print(name, "verified", flush=True)
