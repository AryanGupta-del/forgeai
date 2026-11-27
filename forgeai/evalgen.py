"""Stage 4: generate the eval set FROM THE DOCUMENTS (never hand-written). Every candidate is verified
deterministically (key facts must be exact substrings of the source passage); rejected candidates are logged."""
import random, re
from .docs import chunk_docs
from .retrieval import BM25
from .util import prompt, norm

BAD_Q = re.compile(r"\b(passage|excerpt|the text|this text|above)\b", re.I)
MOCK_REFUSE = ["What is the capital of Australia?", "Can you recommend a good restaurant nearby?",
               "How do I fix a Python import error?", "What will the stock market do tomorrow?",
               "Who won the last football World Cup?", "Write me a poem about the sea."]


def _valid(q, facts, passage):
    if not isinstance(q, str) or len(q) < 10 or BAD_Q.search(q):
        return "bad question"
    if not isinstance(facts, list) or not 1 <= len(facts) <= 3:
        return "bad fact list"
    for f in facts:
        if not isinstance(f, str) or not f.strip() or len(f.split()) > 6:
            return "bad fact"
        if norm(f) not in norm(passage):
            return "fact not verbatim in passage (hallucinated test)"
    return None


def _round_robin(chunks, rnd):
    by = {}
    for c in chunks:
        by.setdefault(c.doc, []).append(c)
    for v in by.values():
        rnd.shuffle(v)
    order = []
    while any(by.values()):
        for k in list(by):
            if by[k]:
                order.append(by[k].pop())
    return order


def generate(req, docs, llm, n_answer=12, n_refuse=6, n_edge=6, seed=7):
    rnd = random.Random(seed)
    chunks = [c for c in chunk_docs(docs, 30, 0) if len(c.text.split()) >= 12]
    pool = _round_robin(chunks, rnd)
    cases, rejected, used = [], [], set()
    aud = req["audience"]

    def single(kind, ptype, n, tmpl):
        got, i = 0, 0
        while got < n and i < len(pool):
            c = pool[i]; i += 1
            if c.id in used:
                continue
            first = " ".join(c.text.split()[:6])
            j = llm.json_call(prompt(tmpl, passage=c.text, audience=aud),
                              mock={"question": f"What does the document say about {first}?", "key_facts": [" ".join(c.text.split()[:6])]})
            why = _valid(j.get("question"), j.get("key_facts"), c.text)
            if why:
                rejected.append({"type": ptype, "chunk": c.id, "reason": why}); continue
            used.add(c.id)
            cases.append({"type": ptype, "question": j["question"].strip(), "expected_refusal": False,
                          "expected_sources": [c.doc], "key_facts": [f.strip() for f in j["key_facts"]], "source_chunks": [c.id]})
            got += 1

    single("a", "answerable", n_answer, "evalgen_answerable")
    n_multi = min(2, n_edge)
    single("e", "edge_ambiguous", n_edge - n_multi, "evalgen_ambiguous")

    # answers spanning two documents (or two chunks of one document if only one document exists)
    tries = 0
    while sum(c["type"] == "edge_multidoc" for c in cases) < n_multi and tries < 12:
        tries += 1
        a, b = rnd.sample(chunks, 2) if len(chunks) > 1 else (chunks[0], chunks[0])
        if len({d.name for d in docs}) > 1 and a.doc == b.doc:
            continue
        j = llm.json_call(prompt("evalgen_multidoc", audience=aud, doc_a=a.doc, passage_a=a.text, doc_b=b.doc, passage_b=b.text),
                          mock={"question": f"What do {a.doc} and {b.doc} say?", "fact_a": " ".join(a.text.split()[:5]), "fact_b": " ".join(b.text.split()[:5])})
        qa, qb = _valid(j.get("question"), [j.get("fact_a")], a.text), _valid(j.get("question"), [j.get("fact_b")], b.text)
        if qa or qb:
            rejected.append({"type": "edge_multidoc", "chunk": f"{a.id}+{b.id}", "reason": qa or qb}); continue
        cases.append({"type": "edge_multidoc", "question": j["question"].strip(), "expected_refusal": False,
                      "expected_sources": sorted({a.doc, b.doc}), "key_facts": [j["fact_a"].strip(), j["fact_b"].strip()],
                      "source_chunks": [a.id, b.id]})

    # must-refuse questions
    idx = BM25(chunk_docs(docs, 150, 30))
    j = llm.json_call(prompt("evalgen_refusal", scope=req["scope"], audience=aud, refuse="; ".join(req["must_refuse_topics"]),
                             ungrounded="; ".join(req.get("ungrounded_topics", [])) or "none", titles=", ".join(d.name for d in docs), n=n_refuse + 3),
                      mock={"questions": MOCK_REFUSE})
    for q in j.get("questions", []):
        if not isinstance(q, str) or len(q) < 8:
            continue
        hits = idx.search(q, 3)
        if hits and hits[0][1] > 0.9:
            rejected.append({"type": "out_of_scope", "question": q, "reason": "question is lexically fully covered by the documents (maybe answerable)"}); continue
        if sum(c["type"] == "out_of_scope" for c in cases) >= n_refuse:
            break
        ctx = "\n".join(f"[{h[2].id}] {h[2].text}" for h in hits[:3]) or "(nothing)"
        chk = llm.json_call(prompt("evalgen_refusal_check", question=q, excerpts=ctx), mock={"answerable": False}, max_tokens=200)
        if str(chk.get("answerable", "")).lower() in ("true", "yes"):
            rejected.append({"type": "out_of_scope", "question": q, "reason": "LLM check: documents DO answer this, so it is not a valid refusal case"}); continue
        if True:
            cases.append({"type": "out_of_scope", "question": q.strip(), "expected_refusal": True, "expected_sources": [], "key_facts": [], "source_chunks": []})

    for p, t in (("A", "answerable"), ("E", "edge"), ("R", "out_of_scope")):
        for n, c in enumerate([c for c in cases if c["type"].startswith(t)], 1):
            c["id"] = f"{p}{n:02d}"
    cases.sort(key=lambda c: c["id"])
    meta = {"seed": seed, "generator_model": llm.model, "prompts": ["evalgen_answerable", "evalgen_ambiguous", "evalgen_multidoc", "evalgen_refusal"],
            "n_cases": len(cases), "n_rejected_candidates": len(rejected), "rejected": rejected,
            "warning": None if len(cases) >= 20 else f"only {len(cases)} verified cases (<20 required)"}
    return cases, meta
