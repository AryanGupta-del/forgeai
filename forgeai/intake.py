"""Stage 1: intake interviewer -> structured requirements document."""
from .util import prompt

UNATTENDED = "(unattended run - no answer available; choose the most reasonable default and list it under assumptions)"


def digest(docs):
    lines = []
    for d in docs:
        head = " ".join(d.text.split()[:70]) if d.kind != "csv" else "\n".join(d.text.splitlines()[:3])
        lines.append(f"- {d.name} ({d.kind}, {len(d.text.split())} words): {head}")
    return "\n".join(lines)


def run_intake(brief, docs, llm, interactive=False, max_questions=5):
    dg = digest(docs)
    qs = llm.json_call(prompt("intake_questions", brief=brief, digest=dg),
                       mock={"questions": ["Who is the main audience?", "What tone should answers have?"]}).get("questions", [])
    qs = [q if isinstance(q, str) else str(q.get("question", q)) for q in qs][:max_questions]
    qa = []
    for q in qs:
        a = input(f"\n[ForgeAI asks] {q}\n> ").strip() if interactive else ""
        qa.append({"question": q, "answer": a or UNATTENDED})
    qa_text = "\n".join(f"Q: {x['question']}\nA: {x['answer']}" for x in qa) or "(none)"
    stems = [d.name.rsplit(".", 1)[0].replace("_", " ") for d in docs]
    mock = {"scope": brief, "audience": "staff", "tone": "professional and concise",
            "must_answer_topics": stems + (["payroll and pension"] if "payroll" in brief.lower() else []),
            "must_refuse_topics": ["legal advice", "anything unrelated to the documents"],
            "assumptions": ["mock run"]}
    req = llm.json_call(prompt("intake_requirements", brief=brief, digest=dg, qa=qa_text), mock=mock)
    for k in ("must_answer_topics", "must_refuse_topics", "assumptions"):
        v = req.get(k) or []
        req[k] = [str(x) for x in (v if isinstance(v, list) else [v])]
    for k in ("scope", "audience", "tone"):
        req[k] = str(req.get(k) or "")
    req["brief"], req["clarifications"], req["documents"] = brief, qa, [d.name for d in docs]
    return req
