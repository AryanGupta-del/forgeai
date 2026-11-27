"""Stage 6: classify every failure, then apply TARGETED fixes (never a full regeneration)."""
import copy, json
from collections import Counter
from .generator import render_prompt
from .util import prompt, norm

CAT_HELP = {
    "prompt_defect": "the right excerpts were retrieved but the answer missed required facts or did not cite the source",
    "hallucination": "the assistant answered something it should have refused, or stated figures that are not in the excerpts",
    "wrong_refusal": "the assistant refused although the answer was in the retrieved excerpts",
    "retrieval_miss": "the needed document was not retrieved",
}


def classify(case, j):
    if j["passed"]:
        return None
    if case["expected_refusal"]:
        return "hallucination"
    if j["refused"]:
        return "retrieval_miss" if not j["retrieval_hit"] else "wrong_refusal"
    if j["fact_coverage"] < 1:
        return "prompt_defect" if j["retrieval_hit"] else "retrieval_miss"
    if j["unsupported_numbers"]:
        return "hallucination"
    return "prompt_defect" if j["retrieval_hit"] else "retrieval_miss"      # facts ok but source not cited/retrieved


LADDER = ["enable_query_rewrite", "raise_top_k", "shrink_chunks"]


def _ladder(ret, name):
    if name == "enable_query_rewrite":
        b, ret["query_rewrite"] = ret["query_rewrite"], True
        return b, True
    if name == "raise_top_k":
        b = ret["top_k"]; ret["top_k"] = min(10, b + 3)
        return b, ret["top_k"]
    b = ret["chunk_size"]; ret["chunk_size"] = max(60, int(b * 0.7)); ret["chunk_overlap"] = max(10, int(ret["chunk_size"] * 0.2))
    return b, ret["chunk_size"]


def _jaccard(a, b):
    a, b = set(norm(a).split()), set(norm(b).split())
    return len(a & b) / max(1, len(a | b))


def _patch_rule(defn, rows, cat, llm, all_cases, tried):
    parts = defn["system_prompt_parts"]
    if len(parts["rules"]) >= 11:
        return None, "rule budget (11) exhausted"
    ex = "\n".join(f"- Q: {r['question']} | A: {r['answer'][:200]!r} | problem: "
                   f"{'answered but should refuse' if r['expected_refusal'] else ('missing ' + str(len(r['missing_facts'])) + ' required fact(s)' if r['missing_facts'] else 'ungrounded figures ' + str(r['unsupported_numbers']) if r['unsupported_numbers'] else 'wrong source')}"
                   for r in rows[:3])
    mock = {"rule": f"Before answering, re-read the excerpts and state exact figures as written ({cat} guard {len(parts['rules'])}). "}
    for _ in range(2):
        rule = str(llm.json_call(prompt("optimizer_patch_rule", rules="\n".join(parts["rules"]), category=cat,
                                  category_help=CAT_HELP[cat], examples=ex), mock=mock).get("rule", "")).strip()
        leaks = any(norm(f) in norm(rule) for c in all_cases for f in c["key_facts"])   # anti-overfitting: no test facts in the prompt
        if 15 <= len(rule) <= 300 and not leaks and all(_jaccard(rule, r) < 0.7 for r in parts["rules"]):
            return rule, None
    return None, "patcher produced only duplicate/leaky/invalid rules"


def apply_fixes(defn, rows, cases, llm, iteration, tried):
    new, changes = copy.deepcopy(defn), []
    by_cat = {}
    for r in rows:
        if r.get("category"):
            by_cat.setdefault(r["category"], []).append(r)
    for cat, items in sorted(by_cat.items(), key=lambda kv: -len(kv[1]))[:2]:       # at most 2 categories per iteration
        ids = [r["id"] for r in items]
        ret, parts = new["retrieval"], new["system_prompt_parts"]

        def log(kind, before, after, why):
            changes.append({"iteration": iteration, "category": cat, "failures_addressed": ids, "change_type": kind,
                            "before": before, "after": after, "why": why})

        addressed_by_gate = False
        if cat == "retrieval_miss":
            step = next((n for n in LADDER if f"{cat}:{n}" not in tried), None)
            if not step:
                log("none", None, None, "retrieval ladder exhausted; failures remain and are reported")
            else:
                tried.add(f"{cat}:{step}")
                b, a = _ladder(ret, step)
                log(step, b, a, "needed document not in retrieved top-k; widening/refining retrieval")
        elif cat == "wrong_refusal":
            gated = [r for r in items if r["gate_refusal"]]
            if gated:
                b = ret["min_score"]
                ret["min_score"] = round(max(0.05, min(r["best_coverage"] for r in gated) - 0.02), 2)
                log("lower_refusal_gate", b, ret["min_score"], "deterministic gate refused answerable questions")
            rest = [r for r in items if not r["gate_refusal"]]
            if rest:
                rule, err = _patch_rule(new, rest, cat, llm, cases, tried)
                if rule:
                    parts["rules"].append(rule)
                log("add_rule" if rule else "none", None, rule, "model refused despite relevant excerpts" if rule else err)
        elif cat == "hallucination":
            bad = [r for r in items if r["expected_refusal"] and not r["gate_refusal"]]
            good = [r["best_coverage"] for r in rows if not r["expected_refusal"] and r["passed"]]
            if bad and good and not new["tools"] and max(r["best_coverage"] for r in bad) < min(good):
                b = ret["min_score"]
                ret["min_score"] = round((max(r["best_coverage"] for r in bad) + min(good)) / 2, 2)
                log("calibrate_refusal_gate", b, ret["min_score"],
                    "failing refuse-cases retrieve less relevant text than passing answer-cases; threshold set between them (calibrated on the eval set)")
                addressed_by_gate = True
            rest = [r for r in items if not (addressed_by_gate and r["expected_refusal"])]
            if rest:
                rule, err = _patch_rule(new, rest, cat, llm, cases, tried)
                if rule:
                    parts["rules"].append(rule)
                log("add_rule" if rule else "none", None, rule, "answered without support" if rule else err)
        else:   # prompt_defect
            rule, err = _patch_rule(new, items, cat, llm, cases, tried)
            if rule:
                parts["rules"].append(rule)
            log("add_rule" if rule else "none", None, rule, "answer missed facts present in retrieved excerpts" if rule else err)
    new["system_prompt"] = render_prompt(new["system_prompt_parts"])
    return new, [c for c in changes if c["change_type"] != "none"], [c for c in changes if c["change_type"] == "none"]
