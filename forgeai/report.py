"""Stage 7: honest report. Written by deterministic code from the run data (not by an LLM), so it cannot flatter itself."""
import math

WHY = {
    "retrieval_miss": "the needed document/passage was not in the retrieved top-k (search problem, not a wording problem)",
    "prompt_defect": "right excerpts retrieved, but the small model dropped a required fact or did not cite the source",
    "hallucination": "answered when it should have refused, or produced figures that appear nowhere in the context",
    "wrong_refusal": "refused although the answer was in the retrieved excerpts",
}


def wilson(p, n, z=1.96):
    if n == 0:
        return 0, 0
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


def build(run, req, defn, meta, scorecard, changes, unfixed, rows, caveats):
    first, last = scorecard[0], scorecard[-1]
    lo, hi = wilson(last["pass_rate"], last["n"])
    L = [f"# ForgeAI quality report: {defn['name']}", "",
         f"**Final pass rate: {last['passed']}/{last['n']} = {last['pass_rate']:.0%}** "
         f"(95% interval for the true rate on unseen questions: {lo:.0%}-{hi:.0%}). Baseline was {first['pass_rate']:.0%}.", "",
         "## Requirements and groundability",
         f"- Scope: {req['scope']}", f"- Audience: {req['audience']} | Tone: {req['tone']}",
         f"- Must answer: {', '.join(req['must_answer_topics']) or '-'}",
         f"- Must refuse: {', '.join(req['must_refuse_topics']) or '-'}"]
    L += [f"- WARNING: {w}" for w in req.get("warnings", [])]
    L += ["", "## Tools", *[f"- {'ATTACHED' if d['attached'] else 'not attached'} `{d['tool']}`: {d['reason']}" for d in defn["tool_decisions"]],
          "", "## Per-iteration scorecard", "", "| iter | pass rate | answerable | out_of_scope | edge | failures by category | accepted |", "|---|---|---|---|---|---|---|"]
    for s in scorecard:
        bt = s["by_type"]
        g = lambda k: f"{sum(v['passed'] for t, v in bt.items() if t.startswith(k))}/{sum(v['n'] for t, v in bt.items() if t.startswith(k))}"
        L.append(f"| {s['iteration']} | {s['passed']}/{s['n']} ({s['pass_rate']:.0%}) | {g('answerable')} | {g('out_of_scope')} | {g('edge')} | {s['failure_categories'] or '-'} | {s.get('accepted', 'baseline')} |")
    L += ["", "## Change log (what changed, why, which failures, score before -> after)"]
    for c in changes:
        L.append(f"- iter {c['iteration']} `{c['change_type']}` [{c['category']}] addressed {c['failures_addressed']}: "
                 f"{c['before'] if c['before'] is not None else '-'} -> {c['after']}. Why: {c['why']}. Score {c['score_before']:.0%} -> {c['score_after']:.0%}. **{c['outcome']}**")
    L += [f"- iter {u['iteration']} no fix possible for [{u['category']}] {u['failures_addressed']}: {u['why']}" for u in unfixed]
    L += ["", "## What still fails and why"]
    fails = [r for r in rows if not r["passed"]]
    if not fails:
        L.append("Nothing failed on this eval set. That does NOT prove the agent is perfect; see limitations.")
    for r in fails:
        detail = (f"missing facts {r['missing_facts']}" if r["missing_facts"] else
                  f"ungrounded numbers {r['unsupported_numbers']}" if r["unsupported_numbers"] else
                  "answered instead of refusing" if r["expected_refusal"] else "source not cited/retrieved")
        L.append(f"- **{r['id']}** ({r['type']}, {r['category']}): {r['question']}\n  - why: {WHY[r['category']]}; {detail}\n  - agent said: {r['answer'][:160]!r}")
    L += ["", "## Limitations of this evaluation (read before trusting the number)", *[f"- {c}" for c in caveats]]
    return "\n".join(L) + "\n"
