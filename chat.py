#!/usr/bin/env python3
"""Generic chat runner: loads ANY agent_definition.json produced by ForgeAI.
   python chat.py runs/hr/agent_definition.json [--docs demos/hr_policy/docs] [--debug]"""
import argparse, json
from forge import load_env

if __name__ == "__main__":
    load_env()
    from forgeai.agent_runtime import Agent
    ap = argparse.ArgumentParser()
    ap.add_argument("definition")
    ap.add_argument("--docs", help="override the knowledge folder stored in the definition")
    ap.add_argument("--debug", action="store_true", help="show retrieved chunks, tool calls, raw fields")
    a = ap.parse_args()
    agent = Agent(json.load(open(a.definition, encoding="utf-8")), a.docs)
    print(f"Agent '{agent.d['name']}' ready. Tools: {agent.d['tools'] or 'none'}. Type 'quit' to exit.\n")
    while True:
        try:
            q = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in ("quit", "exit", ""):
            if q: break
            continue
        r = agent.answer(q)
        print(("[refused] " if r["refused"] else "") + r["answer"])
        if r["sources"]:
            print("sources:", ", ".join(r["sources"]))
        if a.debug:
            print(json.dumps({k: r[k] for k in ("retrieved", "best_coverage", "tool_calls", "contract_ok", "gate_refusal")}, indent=1))
        print()
