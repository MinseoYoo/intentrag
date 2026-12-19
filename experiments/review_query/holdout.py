from .build import ROOT, build, norm, rows

NEW = ROOT / "phase9" / "holdout"


def main():
    NEW.mkdir(parents=True, exist_ok=True)
    old = rows(ROOT / "products.jsonl")
    titles = {norm(p["title"]) for p in old}
    exclude = {p["product_id"] for p in old}
    exclude.update(
        p["product_id"] for p in rows(ROOT / "pool.jsonl") if norm(p["title"]) in titles
    )
    build(NEW, exclude)
    for p in rows(NEW / "products.jsonl"):
        print(p["title"][:27], end="|")


if __name__ == "__main__":
    main()
