"""Stage 5: judge. Deterministic checks first; the LLM judge only resolves paraphrase, with bias defences:
 - verbosity: per-fact binary checks against a reference (no holistic quality score)
 - position bias: the fact list is judged twice (original + reversed order); a fact counts only if BOTH passes agree
 - self-preference: judge model is configured separately from the generator (flagged if identical)
 - sycophancy/hallucinated judging: every 'present' verdict must quote evidence that really exists in the answer"""
import re
from .util import prompt, norm, fact_in, numbers
from .llm import LLMError

REFUSAL = re.compile(r"(i can only help with|i can(?:no|')t help with|i cannot help|not covered (?:in|by)|"
                     r"(?:do not|don't) have (?:that |any |enough )?information|outside (?:of )?(?:the|my) scope|"
                     r"unable to (?:find|answer)|cannot be answered from|couldn't find that)", re.I)


def _llm_facts(llm, answer, facts):
    def one(order):
        listing = "\n".join(f"{i+1}. {facts[i]}" for i in order)
        j = llm.json_call(prompt("judge_facts", answer=answer, facts=listing), mock={"results": []}, temperature=0, max_tokens=500)
        res = {}
        for r in j.get("results", []):
            try:
                i = order[int(r["id"]) - 1]
            except Exception:
                continue
            ev = str(r.get("evidence", ""))
            res[i] = bool(r.get("present")) and bool(ev) and norm(ev) in norm(answer)   # evidence must really be in the answer
        return res
    try:
        n = len(facts)
        a, b = one(list(range(n))), one(list(range(n))[::-1])
        return [bool(a.get(i) and b.get(i)) for i in range(n)]
    except LLMError:
        return [False] * len(facts)


def judge_case(case, res, judge_llm):
    ans = res["answer"] or ""
    out = {"id": case["id"], "type": case["type"], "question": case["question"], "expected_refusal": case["expected_refusal"],
           "answer": ans, "sources_cited": res["sources"], "retrieved_docs": sorted({r["doc"] for r in res["retrieved"]}),
           "best_coverage": res["best_coverage"], "gate_refusal": res["gate_refusal"], "contract_ok": res["contract_ok"],
           "tool_calls": [t["name"] for t in res["tool_calls"]], "missing_facts": [], "unsupported_numbers": [],
           "fact_coverage": None, "grounded": None, "retrieval_hit": None, "judge_method": "deterministic"}
    flagged = bool(res["refused"])
    if case["expected_refusal"]:
        refused = flagged or bool(REFUSAL.search(ans))
        out.update(refused=refused, passed=refused)
        return out

    facts = case["key_facts"]
    present = [fact_in(f, ans) for f in facts]
    if not flagged and not all(present):
        llm_present = _llm_facts(judge_llm, ans, facts)
        present = [p or l for p, l in zip(present, llm_present)]
        out["judge_method"] = "deterministic+llm"
    cov = sum(present) / len(facts)
    refused = flagged or (bool(REFUSAL.search(ans)) and cov < 1)
    ctx_nums = numbers(res["context"]) | numbers(case["question"])
    unsupported = sorted(numbers(ans) - ctx_nums)
    cited, expected = set(res["sources"]), set(case["expected_sources"])
    out.update(refused=refused, fact_coverage=round(cov, 2), missing_facts=[f for f, p in zip(facts, present) if not p],
               unsupported_numbers=unsupported, retrieval_hit=expected <= set(out["retrieved_docs"]),
               grounded=(not unsupported) and bool(cited & expected))
    out["passed"] = (not refused) and cov == 1 and out["grounded"]
    return out
