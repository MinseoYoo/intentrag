"""Load selected credentials as literal values, without executing shell code."""
import os
import runpy
import sys
from pathlib import Path

def load_workspace_env():
    env = Path(__file__).resolve().parents[4] / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            key = key.strip()
            if sep and key in {
                "LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "OPENAI_API_KEY", "OPENAI_MODEL"
            }:
                os.environ.setdefault(key, value.strip().strip("\"'"))


if __name__ == "__main__":
    load_workspace_env()
    for source, target in [("LLM_API_KEY", "OPENAI_API_KEY"), ("LLM_MODEL", "OPENAI_MODEL")]:
        if os.environ.get(source):
            os.environ.setdefault(target, os.environ[source])
    args = sys.argv[1:]
    if "--offline" in args:
        args.remove("--offline")
    elif "--model" not in args and not any(a.startswith("--model=") for a in args):
        model = os.getenv("OPENAI_MODEL")
        if not model:
            raise SystemExit("Set LLM_MODEL in the workspace .env, or pass --offline.")
        args = ["--model", model, *args]
    sys.argv = [str(Path(__file__).with_name("compare.py")), *args]
    runpy.run_path(sys.argv[0], run_name="__main__")
