"""Prepare blinded claim sheets and counterbalanced user task assignments."""

import argparse
import shutil
from pathlib import Path

from experiments.evaluation_packets import load, save, sheet


def prepare(root):
    h = root / "p1/human"
    h.mkdir()
    for n in (1, 2):
        shutil.copyfile(root / f"inputs/answers/judge{n}.csv", h / f"judge{n}.csv")
    packets = load(root / "p1/packets.json")
    for n in (1, 2):
        sheet(
            h / f"claims{n}.csv",
            [
                "id",
                "model",
                "aspect",
                "claim",
                "citation_line",
                "quote",
                "verdict",
                "reason",
            ],
            [
                {
                    "id": a["id"],
                    "model": c["model"],
                    "aspect": c["aspect"],
                    "claim": c["claim"],
                    "citation_line": c["line"],
                    "quote": c["quote"],
                }
                for a in packets
                for c in a["citations"]
            ],
        )
        sheet(
            h / f"pairs{n}.csv",
            ["id", "model", "aspect", "state", "reason"],
            [
                {"id": a["id"], "model": m, "aspect": aspect}
                for a in packets
                for aspect, ms in a["targets"].items()
                for m in ms
            ],
        )
    s = root / "p2"
    sheet(
        s / "sessions.csv",
        [
            "participant",
            "task",
            "arm",
            "decision",
            "reason",
            "completed",
            "seconds",
            "followups",
            "external_searches",
        ],
        [],
    )
    sheet(
        s / "intake.csv",
        ["id", "source_id", "family", "split", "text", "consent_version"],
        [],
    )
    for block in (0, 1):
        sheet(
            s / f"allocation{block}.csv",
            ["task", "arm"],
            [
                {"task": c["id"], "arm": ("intentrag", "sequential")[(i + block) % 2]}
                for i, c in enumerate(load(root / "p1/synthetic.json"))
            ],
        )
    save(
        s / "tasks.json",
        [
            {"task": c["id"], "question": c["query"]}
            for c in load(root / "p1/synthetic.json")
        ],
    )
    shutil.copyfile("plans/user-session.md", s / "instructions.md")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    prepare(p.parse_args().root)
