"""Stage 3: turn requirements + documents into a declarative agent definition."""
import datetime, json
from .tools import REGISTRY, registry_text, applicable
from .util import prompt, slug

BASE_RULES = [
    "Answer ONLY from the EXCERPTS and TOOL RESULTS provided. Never use outside knowledge.",
    "List the source file names you used in the \"sources\" field.",
    "If the excerpts do not contain the answer, set refused=true and say briefly what is missing; never guess.",
    "Politely refuse every topic listed under REFUSE, even if you know the answer.",
    "If the question is ambiguous, answer the most likely reading and state your assumption in one sentence.",
]


def render_prompt(p):
    """system prompt is rendered from editable parts, so the optimizer can patch ONE part instead of regenerating."""
    return (f"{p['persona']}\n\nSCOPE: {p['scope']}\nAUDIENCE: {p['audience']}\nTONE: {p['tone']}\n\n"
            "ANSWER questions about:\n" + "\n".join(f"- {t}" for t in p["answer_topics"]) +
            "\n\nREFUSE:\n" + "\n".join(f"- {t}" for t in p["refuse_topics"]) +
            "\n\nRULES:\n" + "\n".join(f"{i+1}. {r}" for i, r in enumerate(p["rules"])))


def select_tools(req, docs, llm):
    evidence = req["brief"] + " " + " ".join(req["must_answer_topics"]) + " " + req["scope"]
    mock = {"tools": [{"name": n, "reason": "mock"} for n in REGISTRY if applicable(n, evidence, docs)[0]]}
    j = llm.json_call(prompt("tool_select", brief=req["brief"], topics=", ".join(req["must_answer_topics"]),
                             registry=registry_text()), mock=mock)
    proposed = {t.get("name"): t.get("reason", "") for t in j.get("tools", []) if isinstance(t, dict)}
    decisions, attached = [], []
    for n in REGISTRY:
        ok, why = applicable(n, evidence, docs)
        if n in proposed and ok:
            attached.append(n)
            decisions.append({"tool": n, "attached": True, "reason": proposed[n] or why})
        elif n in proposed:
            decisions.append({"tool": n, "attached": False, "reason": f"proposed by model but rejected by gate: {why}"})
        else:
            decisions.append({"tool": n, "attached": False, "reason": "not proposed" + ("" if not ok else " (gate would allow it)")})
    return attached, decisions


def generate_definition(req, docs, docs_dir, llm):
    persona = llm.json_call(prompt("gen_system_prompt", requirements=json.dumps(
        {k: req[k] for k in ("scope", "audience", "tone")}, indent=1)),
        mock={"persona": f"You are an assistant for {req['audience']}. Answer clearly and only from the documents."}).get("persona", "")
    parts = {"persona": persona, "scope": req["scope"], "audience": req["audience"], "tone": req["tone"],
             "answer_topics": req["must_answer_topics"], "refuse_topics": req["must_refuse_topics"], "rules": list(BASE_RULES)}
    tools, decisions = select_tools(req, docs, llm)
    words = sum(len(d.text.split()) for d in docs)
    has_csv = any(d.kind == "csv" for d in docs)
    return {
        "name": slug(req["scope"][:40]), "created": datetime.date.today().isoformat(),
        "knowledge_dir": docs_dir,
        "system_prompt": render_prompt(parts), "system_prompt_parts": parts,
        "retrieval": {"chunk_size": 120 if words < 1500 else 160, "chunk_overlap": 25,
                      "top_k": 5 if has_csv else 4, "min_score": 0.30, "query_rewrite": False},
        "tools": tools, "tool_decisions": decisions,
        "output_contract": {"format": "json", "max_words": 120,
                            "fields": {"answer": "string", "sources": "list[string]", "refused": "bool", "refusal_reason": "string"}},
        "refusal_message": "I can only help with questions covered by the provided documents, and I couldn't find that there.",
    }
