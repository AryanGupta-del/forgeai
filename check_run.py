import json, sys
rows = json.load(open("runs/ship_spares/final_results.json", encoding="utf-8"))
print("cases:", len(rows), "passed:", sum(r["passed"] for r in rows))
tc = [r for r in rows if r["tool_calls"]]
print("cases that used tools:", len(tc), sorted({t for r in tc for t in r["tool_calls"]}))
print("judge methods:", {r["judge_method"] for r in rows})
for r in tc[:3] + [r for r in rows if r["type"] == "edge_multidoc"][:1]:
    print("\n", r["id"], r["type"], "|", r["question"])
    print("  ->", r["answer"][:300])
    print("  facts missing:", r["missing_facts"], "| tools:", r["tool_calls"])
