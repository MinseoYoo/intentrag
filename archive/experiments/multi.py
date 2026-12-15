"""Run LLMMultiSelector via the shared LLM API, reusing the same retrieval and grading."""

import hashlib
import json
import sys
import time
from pathlib import Path

from llama_index.core.output_parsers.base import OutputParserException
from llama_index.core.output_parsers.selection import SelectionOutputParser
from llama_index.core.selectors import LLMMultiSelector

from experiments.llm import ApiModel
from experiments.routes import Engine, grade
from .run import paired, summary


class JsonSelection(SelectionOutputParser):
    def format(self, prompt_template_str):
        return (
            prompt_template_str
            + '\nReturn a JSON array only. Each selected tool must be a separate object. Use double quotes around every key and string. Example for both tools: [{{"choice":1,"reason":"catalog"}},{{"choice":2,"reason":"reviews"}}]. For a single tool return a one-element array.'
        )


def evaluate(engine, selector, row):
    split, family, kind, q, gold = row
    start = time.perf_counter()
    try:
        indices = selector.select(engine.tools[:2], q).inds
        if len(set(indices)) != len(indices):
            raise ValueError("duplicate sources")
        route = {(0,): "catalog", (1,): "review", (0, 1): "parallel"}[
            tuple(sorted(indices))
        ]
    except (
        OutputParserException,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        IndexError,
    ) as exc:
        result = {
            "query": q,
            "route": None,
            "success": 0,
            "coverage": 0,
            "calls": 0,
            "error": "selection:" + type(exc).__name__,
        }
    else:
        result = grade(engine.run(q, route), gold)
    result.update(
        method="multi",
        family=family,
        split=split,
        kind=kind,
        ms=1000 * (time.perf_counter() - start),
    )
    return result


def run(source, out):
    if out.exists():
        raise FileExistsError(out)
    raw = source.read_bytes()
    data = json.loads(raw)
    engine = Engine(data["products"])
    model = ApiModel()
    selector = LLMMultiSelector.from_defaults(
        llm=model, max_outputs=2, output_parser=JsonSelection()
    )
    logs = []
    for row in data["queries"]:
        r = evaluate(engine, selector, row)
        r.update(raw=model._raw, tokens=model._usage, planning_calls=1)
        logs.append(r)
    test = [r for r in logs if r["split"] == "test"]
    intent = [
        dict(grade(engine.run(q, "intent"), gold), family=f)
        for sp, f, _, q, gold in data["queries"]
        if sp == "test"
    ]
    report = {
        "model": model.metadata.model_name,
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "test": summary(test),
        "intent_vs_multi": paired(intent, test),
        "selection_errors": sum(r["route"] is None for r in test),
        "tokens": {
            k: sum(r["tokens"][k] for r in test)
            if all(r["tokens"].get(k) is not None for r in test)
            else None
            for k in ("input", "output")
        },
    }
    out.mkdir(parents=True, exist_ok=False)
    (out / "report.json").write_text(json.dumps(report, indent=2))
    (out / "trace.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in logs)
    )
    print(report)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
