"""Stage 2: groundability guard. Flags topics the documents cannot support BEFORE any agent is generated."""
from .docs import chunk_docs
from .retrieval import BM25
from .tools import registry_text, applicable
from .util import prompt


def check(req, docs, llm):
    idx = BM25(chunk_docs(docs, 150, 30))
    results = []
    for topic in req["must_answer_topics"]:
        hits = idx.search(topic, 5)
        cov = max((h[1] for h in hits), default=0.0)
        ex = "\n".join(f"[{h[2].id}] {h[2].text}" for h in hits[:4]) or "(nothing retrieved)"
        j = llm.json_call(prompt("groundability", topic=topic, excerpts=ex, tools=registry_text()),
                          mock={"verdict": "supported" if cov >= 0.5 else "unsupported", "supported_by": "documents", "missing": ""})
        verdict, by = str(j.get("verdict", "unsupported")).lower(), str(j.get("supported_by", "none"))
        if by.startswith("tool:"):               # trust a tool claim only if the tool is actually applicable
            name = by.split(":", 1)[1]
            from .tools import REGISTRY
            if name not in REGISTRY or not applicable(name, topic + " " + req["brief"], docs)[0]:
                verdict, by = "unsupported", "none"
        elif verdict != "unsupported" and cov < 0.25:   # lexical evidence contradicts the LLM
            verdict, j["missing"] = "unsupported", f"(overridden: only {cov:.2f} lexical coverage in documents) " + str(j.get("missing", ""))
        if verdict == "unsupported":
            from .tools import REGISTRY
            for n in REGISTRY:
                if applicable(n, topic, docs)[0]:
                    verdict, by = "supported", f"tool:{n}"
                    break
        results.append({"topic": topic, "verdict": verdict, "supported_by": by, "lexical_coverage": round(cov, 3),
                        "evidence": [h[2].id for h in hits[:3]], "missing": str(j.get("missing", ""))})
    ok = [r["topic"] for r in results if r["verdict"] != "unsupported"]
    bad = [r for r in results if r["verdict"] == "unsupported"]
    req["groundability"] = results
    req["ungrounded_topics"] = [r["topic"] for r in bad]
    req["partially_grounded_topics"] = [r["topic"] for r in results if r["verdict"] == "partial"]
    req["warnings"] = [f"GROUNDABILITY: the documents cannot support '{r['topic']}'. {r['missing']} "
                       "The agent will refuse this topic instead of guessing." for r in bad]
    req["must_answer_topics"] = ok
    req["must_refuse_topics"] += [f"{r['topic']} (not covered by the provided documents)" for r in bad]
    req["status"] = "ok" if ok else "blocked"
    if not ok:
        req["warnings"].append("BLOCKED: no requested topic is supported by the documents; no agent was generated.")
    return req
