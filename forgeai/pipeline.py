"""Orchestrator: intake -> groundability -> generate -> eval-gen -> [evaluate -> classify -> fix -> re-run] x3 -> report."""
import json, copy, pathlib, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from .llm import LLM, STATS, over_budget
from .docs import load_folder
from .intake import run_intake
from . import groundability, generator, evalgen, judge as judge_mod, optimizer, report
from .agent_runtime import Agent


def _save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def summarize(rows, iteration):
    by_type = {}
    for t in sorted({r["type"] for r in rows}):
        sub = [r for r in rows if r["type"] == t]
        by_type[t] = {"n": len(sub), "passed": sum(r["passed"] for r in sub)}
    ans = [r for r in rows if not r["expected_refusal"]]
    ref = [r for r in rows if r["expected_refusal"]]
    return {"iteration": iteration, "n": len(rows), "passed": sum(r["passed"] for r in rows),
            "pass_rate": round(sum(r["passed"] for r in rows) / len(rows), 3), "by_type": by_type,
            "failure_categories": dict(Counter(r["category"] for r in rows if r["category"])),
            "avg_fact_coverage": round(sum(r["fact_coverage"] for r in ans) / max(1, len(ans)), 3),
            "refusal_accuracy": round(sum(r["passed"] for r in ref) / max(1, len(ref)), 3),
            "grounded_rate": round(sum(bool(r["grounded"]) for r in ans) / max(1, len(ans)), 3),
            "contract_ok_rate": round(sum(r["contract_ok"] for r in rows) / len(rows), 3)}


def evaluate(defn, cases, docs_dir, gen, jud, workers):
    agent = Agent(defn, docs_dir, gen)

    def one(c):
        res = agent.answer(c["question"])
        j = judge_mod.judge_case(c, res, jud)
        j["category"] = optimizer.classify(c, j)
        return j
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(one, cases))


def run_factory(brief_path, docs_dir, out_dir, interactive=False, max_iters=3, workers=4,
                n_answer=12, n_refuse=6, n_edge=6, max_calls=None):
    out = pathlib.Path(out_dir)
    gen, jud = LLM("gen"), LLM("judge")
    brief = pathlib.Path(brief_path).read_text(encoding="utf-8").strip()
    docs = load_folder(docs_dir)
    t0 = time.time()
    _save(out / "run_config.json", {"brief": brief, "docs_dir": str(docs_dir), "provider": gen.provider, "generator_model": gen.model,
                                     "judge_model": jud.model, "max_iters": max_iters, "max_calls": max_calls, "interactive": interactive})
    # 1-2 intake + groundability
    req = run_intake(brief, docs, gen, interactive)
    req = groundability.check(req, docs, gen)
    _save(out / "01_requirements.json", req)
    for w in req["warnings"]:
        print("!!", w)
    if req["status"] == "blocked":
        _save(out / "report.md", "# Blocked\n\n" + "\n".join(f"- {w}" for w in req["warnings"]) + "\n")
        print("Blocked at requirements stage; see report.md"); return None
    # 3 generate
    defn = generator.generate_definition(req, docs, str(docs_dir), gen)
    _save(out / "02_agent_definition_v0.json", defn)
    # 4 eval set
    cases, meta = evalgen.generate(req, docs, gen, n_answer, n_refuse, n_edge)
    _save(out / "03_eval_set.json", cases)
    _save(out / "03_eval_generation_meta.json", meta)
    print(f"eval set: {len(cases)} cases ({meta['n_rejected_candidates']} candidates rejected by verification)")
    # 5-6 evaluate + optimise
    rows = evaluate(defn, cases, docs_dir, gen, jud, workers)
    scorecard = [dict(summarize(rows, 0), accepted="baseline")]
    _save(out / "iterations/iter_0_results.json", rows)
    best_defn, best_rows, changes, unfixed, tried = defn, rows, [], [], set()
    print(f"iter 0: {scorecard[0]['passed']}/{len(cases)}")
    for it in range(1, max_iters + 1):
        if not any(r["category"] for r in best_rows):
            print("all cases pass; stopping"); break
        if over_budget(max_calls):
            print("call budget reached; stopping early"); break
        new, ch, un = optimizer.apply_fixes(best_defn, best_rows, cases, gen, it, tried)
        unfixed += un
        if not ch:
            print("no applicable fix left; stopping"); break
        new_rows = evaluate(new, cases, docs_dir, gen, jud, workers)
        s = summarize(new_rows, it)
        before = max(x["pass_rate"] for x in scorecard if x["accepted"] in ("baseline", "accepted"))
        ok = s["pass_rate"] >= before
        for c in ch:
            c.update(score_before=before, score_after=s["pass_rate"], outcome="kept" if ok else "REVERTED (score dropped)")
        s["accepted"] = "accepted" if ok else "reverted"
        scorecard.append(s); changes += ch
        _save(out / f"iterations/iter_{it}_definition.json", new)
        _save(out / f"iterations/iter_{it}_results.json", new_rows)
        if ok:
            best_defn, best_rows = new, new_rows
        print(f"iter {it}: {s['passed']}/{len(cases)} ({'kept' if ok else 'reverted'}) changes={[c['change_type'] for c in ch]}")
    # 7 outputs
    _save(out / "agent_definition.json", best_defn)
    _save(out / "iteration_log.json", {"changes": changes, "unfixable": unfixed})
    _save(out / "scorecard.json", scorecard)
    _save(out / "final_results.json", best_rows)
    caveats = [
        f"Eval set is {len(cases)} cases generated by an LLM from the same documents; facts were verified as exact substrings, but question quality is not human-reviewed. A rate on {len(cases)} cases has a wide interval (shown above).",
        "The refusal gate / retrieval settings were tuned on this same eval set, so the final score is optimistic versus truly unseen questions.",
        "Judge combines deterministic fact matching with an LLM fact-checker (two passes, reversed order, evidence must be quoted from the answer); it can still miss paraphrases it cannot verify, and can still be wrong.",
        "Grounding check is lexical: it catches invented numbers and wrong citations, not subtly wrong claims that reuse numbers from the context.",
    ]
    if gen.model == jud.model:
        caveats.append(f"WARNING: judge model equals generator model ({gen.model}); self-preference bias is not controlled.")
    if gen.provider == "mock":
        caveats.append("MOCK PROVIDER: this run used canned offline responses; it only proves the pipeline runs, not agent quality.")
    _save(out / "report.md", report.build(out, req, best_defn, meta, scorecard, changes, unfixed, best_rows, caveats))
    _save(out / "run_stats.json", dict(STATS, wall_seconds=round(time.time() - t0, 1)))
    kept = [x for x in scorecard if x["accepted"] in ("baseline", "accepted")][-1]
    print(f"done. final {kept['passed']}/{len(cases)}; artifacts in {out}")
    return best_defn
