#!/usr/bin/env python3
"""ForgeAI factory CLI.  python forge.py --brief brief.txt --docs docs_folder --out runs/my_run"""
import argparse, os, pathlib


def load_env():
    p = pathlib.Path(__file__).parent / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.split(" #")[0].split("\t#")[0].strip()   # drop inline comments
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip().strip('"').strip("'")


if __name__ == "__main__":
    load_env()
    from forgeai.pipeline import run_factory
    ap = argparse.ArgumentParser(description="ForgeAI: brief + documents -> tested agent")
    ap.add_argument("--brief", required=True, help="text file with the one-paragraph brief")
    ap.add_argument("--docs", required=True, help="folder of .txt/.md/.pdf/.csv documents")
    ap.add_argument("--out", required=True, help="output folder for all artifacts")
    ap.add_argument("--interactive", action="store_true", help="ask the clarifying questions in the terminal (default: unattended)")
    ap.add_argument("--max-iters", type=int, default=3)
    ap.add_argument("--workers", type=int, default=3, help="parallel eval workers (lower if you hit rate limits)")
    ap.add_argument("--max-calls", type=int, default=None, help="LLM call budget; stop optimising when reached")
    a = ap.parse_args()
    run_factory(a.brief, a.docs, a.out, a.interactive, min(a.max_iters, 3), a.workers, max_calls=a.max_calls)
