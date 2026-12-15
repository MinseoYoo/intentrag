"""Run from project root: python -m examples.discovery --help."""

import argparse
import json
from importlib import import_module
from pathlib import Path

from intentrag.discovery import METHODS, Discovery


def main():
    parser = argparse.ArgumentParser(
        description="Compare first-response shopping strategies"
    )
    parser.add_argument("query")
    parser.add_argument(
        "--model",
        help="optional module:function, defaults to the configured project LLM",
    )
    parser.add_argument("--method", choices=(*METHODS, "all"), default="intentrag")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument(
        "--architecture", choices=["legacy", "revised"], default="legacy"
    )
    args = parser.parse_args()
    if args.architecture == "revised" and args.method != "intentrag":
        parser.error("The revised architecture supports --method intentrag")

    if args.model:
        module, name = args.model.split(":", 1)
        complete = getattr(import_module(module), name)
    else:
        from experiments.llm import ApiModel

        model = ApiModel()

        def complete(prompt):
            return model.complete(prompt, verbatim=True).text

    engine_type = Discovery
    if args.architecture == "revised":
        from intentrag.revised import RevisedDiscovery

        engine_type = RevisedDiscovery
    engine = engine_type(Path(__file__).resolve().parents[1], complete)
    for method in METHODS if args.method == "all" else [args.method]:
        result = engine.run(args.query, method)
        print(
            json.dumps(
                result if args.trace else {method: result["answers"]},
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
