"""Check whether ESCI contains ranking judgments for the verified model variants."""

import sys
from pathlib import Path

import duckdb


def overlap(mapping, source):
    with duckdb.connect() as db:
        return db.execute(
            """select m.model,m.asin,e.query_id,e.query,e.esci_label,e.split
           from read_csv_auto(?) m left join read_parquet(?) e
           on m.asin=e.product_id and e.product_locale='us'
           where m.status='accept'
           order by m.model,m.asin,e.query_id""",
            [str(mapping), str(source)],
        ).fetchall()


if __name__ == "__main__":
    import csv

    writer = csv.writer(sys.stdout)
    writer.writerow(["model", "asin", "query_id", "query", "label", "split"])
    writer.writerows(overlap(Path("pilot/sony/models.csv"), Path(sys.argv[1])))
