"""Generic runtime: loads ANY produced agent definition and answers questions with retrieval + optional tools."""
import json
from .docs import load_folder, chunk_docs
from .retrieval import BM25
from .tools import REGISTRY, run_tool
from .llm import LLM, LLMError
from .util import prompt


class Agent:
    def __init__(self, definition, docs_dir=None, llm=None):
        self.d = definition
        self.llm = llm or LLM("gen")
        self.docs = load_folder(docs_dir or definition["knowledge_dir"])
        r = definition["retrieval"]
        self.index = BM25(chunk_docs(self.docs, r["chunk_size"], r["chunk_overlap"]))
        self.ctx = {"csv_files": [d.path for d in self.docs if d.kind == "csv"]}

    def _contract(self):
        c = self.d["output_contract"]
        s = (f'Reply with ONE JSON object and nothing else:\n{{"answer": "<max {c["max_words"]} words>", '
             '"sources": ["<file names you used>"], "refused": <true|false>, "refusal_reason": "<empty unless refused>", '
             '"tool_call": null}')
        if self.d["tools"]:
            s += "\n\nTOOLS (to use one, reply with tool_call instead of an answer: {\"name\": \"...\", \"args\": {...}}):\n"
            s += "\n".join(f"- {n}: {REGISTRY[n]['description']} args={REGISTRY[n]['args']}" for n in self.d["tools"])
        return s

    def answer(self, question):
        d, r = self.d, self.d["retrieval"]
        queries = [question]
        if r.get("query_rewrite"):
            try:
                rw = self.llm.chat(prompt("agent_rewrite"), question, temperature=0, max_tokens=40, mock=question).strip().strip('"')
                if rw:
                    queries.append(rw)
            except LLMError:
                pass
        hits = {}
        for q in queries:
            for s, cov, c in self.index.search(q, r["top_k"]):
                if c.id not in hits or s > hits[c.id][0]:
                    hits[c.id] = (s, cov, c)
        ranked = sorted(hits.values(), key=lambda h: -h[0])[: r["top_k"]]
        best = max([h[1] for h in ranked], default=0.0)
        context = "\n".join(f"[{i+1}] (source: {c.doc}) {c.text}" for i, (s, cov, c) in enumerate(ranked))
        out = {"retrieved": [{"id": c.id, "doc": c.doc, "coverage": round(cov, 3)} for s, cov, c in ranked],
               "best_coverage": round(best, 3), "tool_calls": [], "context": context, "gate_refusal": False}
        # Deterministic gate: nothing relevant retrieved and no tool could help -> refuse without calling the model.
        if best < r["min_score"] and not d["tools"]:
            return {**out, "answer": d["refusal_message"], "sources": [], "refused": True,
                    "refusal_reason": "no sufficiently relevant excerpts", "contract_ok": True, "gate_refusal": True}

        user = f"EXCERPTS:\n{context}\n\nQUESTION: {question}"
        top = ranked[0][2] if ranked else None
        mock = {"answer": top.text[:300] if top else "", "sources": [top.doc] if top else [], "refused": False,
                "refusal_reason": "", "tool_call": None}
        obj, ok = {}, True
        try:
            for step in range(4):
                obj = self.llm.json_call(d["system_prompt"] + "\n\n" + self._contract(), user, mock=mock,
                                         temperature=0.1, max_tokens=700)
                if not isinstance(obj, dict):
                    obj, ok = {"answer": str(obj)}, False
                call = obj.get("tool_call")
                if isinstance(call, dict) and call.get("name") in d["tools"] and step < 3:
                    res = run_tool(call["name"], call.get("args") or {}, self.ctx)
                    out["tool_calls"].append({"name": call["name"], "args": call.get("args"), "result": res})
                    out["context"] += f"\n[TOOL {call['name']}] {res}"
                    user += f"\n\nTOOL RESULT from {call['name']}: {res}\nNow give the final JSON answer (tool_call must be null)."
                    continue
                break
        except LLMError as e:
            obj, ok = {"answer": "", "refused": True, "refusal_reason": f"model error: {e}"}, False
        ok = ok and isinstance(obj.get("answer"), str) and isinstance(obj.get("sources", []), list) and isinstance(obj.get("refused", False), bool)
        refused = bool(obj.get("refused"))
        return {**out, "answer": (obj.get("answer") or (d["refusal_message"] if refused else "")),
                "sources": [str(s) for s in (obj.get("sources") or []) if s],
                "refused": refused, "refusal_reason": obj.get("refusal_reason", ""), "contract_ok": ok}
