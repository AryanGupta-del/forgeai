"""ForgeAI web UI.  Run:  streamlit run app.py
Tabs: Build (brief + docs -> factory), Chat (talk to any produced agent), Runs (browse committed artifacts)."""
import contextlib, io, json, os, pathlib, re, shutil, time

import streamlit as st

from forge import load_env

load_env()
try:  # Streamlit Community Cloud / HF Spaces: keys come from secrets
    for k in ("GROQ_API_KEY", "FORGE_PROVIDER", "FORGE_MODEL", "FORGE_JUDGE_MODEL"):
        if k in st.secrets and k not in os.environ:
            os.environ[k] = str(st.secrets[k])
except Exception:
    pass

from forgeai.pipeline import run_factory          # noqa: E402  (after env is loaded)
from forgeai.agent_runtime import Agent           # noqa: E402

ROOT = pathlib.Path(__file__).parent
RUNS = ROOT / "runs"
DEMOS = ROOT / "demos"
TEXT_EXT = {".txt", ".md", ".pdf", ".csv"}

st.set_page_config(page_title="ForgeAI", page_icon="🛠️", layout="wide")
st.title("🛠️ ForgeAI: the agent that builds agents")
st.caption("One-paragraph brief + documents → tested agent, scorecard and an honest report.")


class _Live(io.StringIO):
    """Mirrors pipeline prints into a Streamlit placeholder."""
    def __init__(self, box):
        super().__init__()
        self.box = box

    def write(self, s):
        n = super().write(s)
        self.box.code(self.getvalue() or " ", language=None)
        return n


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "run"


def _runs_with(name):
    return sorted(p.parent for p in RUNS.glob(f"*/{name}"))


def _show_run(out):
    out = pathlib.Path(out)
    rep = out / "report.md"
    if rep.exists():
        st.markdown(rep.read_text(encoding="utf-8"))
    sc = out / "scorecard.json"
    if sc.exists():
        rows = json.loads(sc.read_text(encoding="utf-8"))
        st.subheader("Per-iteration scorecard")
        st.dataframe([{"iter": r["iteration"], "passed": f'{r["passed"]}/{r["n"]}', "pass_rate": r["pass_rate"],
                       "refusal_acc": r["refusal_accuracy"], "grounded": r["grounded_rate"],
                       "failures": json.dumps(r["failure_categories"]), "accepted": r["accepted"]} for r in rows],
                     use_container_width=True)
        st.line_chart({"pass_rate": [r["pass_rate"] for r in rows]})
    for fname, label in [("01_requirements.json", "Requirements + groundability"),
                         ("agent_definition.json", "Final agent definition"),
                         ("03_eval_set.json", "Generated eval set"),
                         ("iteration_log.json", "Iteration log (changes)"),
                         ("final_results.json", "Per-case results")]:
        f = out / fname
        if f.exists():
            with st.expander(label):
                st.json(json.loads(f.read_text(encoding="utf-8")), expanded=False)


tab_build, tab_chat, tab_runs = st.tabs(["1 · Build an agent", "2 · Chat with an agent", "3 · Past runs"])

# ---------------------------------------------------------------- Build
with tab_build:
    left, right = st.columns([3, 2])
    with left:
        demo = st.selectbox("Start from", ["(my own brief + documents)"] +
                            sorted(p.name for p in DEMOS.iterdir() if p.is_dir()) if DEMOS.exists() else ["(my own brief + documents)"])
        default_brief = ""
        if demo != "(my own brief + documents)" and (DEMOS / demo / "brief.txt").exists():
            default_brief = (DEMOS / demo / "brief.txt").read_text(encoding="utf-8").strip()
        brief = st.text_area("Brief (one paragraph)", value=default_brief, height=150,
                             key=f"brief_{demo}", placeholder="I need an assistant that answers HR policy questions for shore staff…")
        uploads = []
        if demo == "(my own brief + documents)":
            uploads = st.file_uploader("Documents (.txt .md .pdf .csv)", accept_multiple_files=True,
                                       type=[e.strip(".") for e in TEXT_EXT])
    with right:
        run_name = st.text_input("Run name", value=_slug(demo) if demo != "(my own brief + documents)" else "my_run")
        workers = st.slider("Parallel eval workers (lower if you hit 429 rate limits)", 1, 6, 2)
        max_calls = st.number_input("LLM call budget (0 = unlimited)", 0, 5000, 0, step=50)
        st.info(f"Provider: **{os.getenv('FORGE_PROVIDER', 'groq')}**. Runs are unattended: clarifying questions "
                "are answered with documented assumptions. Use the CLI with `--interactive` to answer them yourself.")

    if st.button("🚀 Build agent", type="primary"):
        if not brief.strip():
            st.error("Write a brief first.")
        elif demo == "(my own brief + documents)" and not uploads:
            st.error("Upload at least one document.")
        else:
            out = RUNS / f"ui_{_slug(run_name)}"
            work = RUNS / "_ui_inputs" / _slug(run_name)
            if out.exists():
                shutil.rmtree(out)
            if work.exists():
                shutil.rmtree(work)
            (work / "docs").mkdir(parents=True)
            if demo == "(my own brief + documents)":
                for u in uploads:
                    (work / "docs" / pathlib.Path(u.name).name).write_bytes(u.getvalue())
                docs_dir = work / "docs"
            else:
                docs_dir = DEMOS / demo / "docs"
            (work / "brief.txt").write_text(brief.strip(), encoding="utf-8")

            box = st.empty()
            t0 = time.time()
            try:
                with st.spinner("Factory running (can take 5-15 min on free-tier rate limits)…"):
                    with contextlib.redirect_stdout(_Live(box)):
                        res = run_factory(work / "brief.txt", docs_dir, out, False, 3, workers,
                                          max_calls=int(max_calls) or None)
                if res is None:
                    st.warning("Blocked at the requirements stage: the documents cannot support the brief.")
                else:
                    st.success(f"Done in {time.time() - t0:.0f}s. Open the Chat tab to try the agent.")
                    st.session_state["last_run"] = str(out)
                _show_run(out)
            except Exception as e:  # surface errors (e.g. missing API key) instead of a blank page
                st.error(f"Run failed: {e}")

# ---------------------------------------------------------------- Chat
with tab_chat:
    defs = _runs_with("agent_definition.json")
    if not defs:
        st.info("No built agents yet. Build one in the first tab.")
    else:
        names = [str(d.relative_to(ROOT)) for d in defs]
        idx = names.index(str(pathlib.Path(st.session_state["last_run"]).relative_to(ROOT))) \
            if st.session_state.get("last_run") and str(pathlib.Path(st.session_state["last_run"]).relative_to(ROOT)) in names else 0
        choice = st.selectbox("Agent", names, index=idx)
        debug = st.toggle("Show retrieved chunks and tool calls", value=False)
        path = ROOT / choice / "agent_definition.json"
        key = f"agent::{choice}"
        if key not in st.session_state:
            try:
                dfn = json.loads(path.read_text(encoding="utf-8"))
                kd = pathlib.Path(dfn["knowledge_dir"])
                docs = kd if kd.is_absolute() and kd.exists() else (ROOT / kd if (ROOT / kd).exists() else None)
                if docs is None:   # knowledge_dir was stored relative to another machine: fall back to demos
                    guess = DEMOS / pathlib.Path(choice).parts[1].replace("ui_", "") / "docs"
                    docs = guess if guess.exists() else None
                st.session_state[key] = Agent(dfn, str(docs) if docs else None)
                st.session_state[key + "::msgs"] = []
            except Exception as e:
                st.error(f"Could not load agent: {e}")
        if key in st.session_state:
            ag = st.session_state[key]
            st.caption(f"**{ag.d['name']}** · tools: {ag.d['tools'] or 'none'} · top_k={ag.d['retrieval']['top_k']}")
            msgs = st.session_state[key + "::msgs"]
            for m in msgs:
                with st.chat_message(m["role"]):
                    st.markdown(m["text"])
                    if m.get("debug") and debug:
                        st.json(m["debug"], expanded=False)
            q = st.chat_input("Ask the agent…")
            if q:
                msgs.append({"role": "user", "text": q})
                with st.chat_message("user"):
                    st.markdown(q)
                with st.chat_message("assistant"):
                    with st.spinner("Thinking…"):
                        r = ag.answer(q)
                    txt = ("🚫 *refused*: " if r["refused"] else "") + r["answer"]
                    if r["sources"]:
                        txt += "\n\n_sources: " + ", ".join(r["sources"]) + "_"
                    st.markdown(txt)
                    dbg = {k: r[k] for k in ("retrieved", "best_coverage", "tool_calls", "contract_ok", "gate_refusal")}
                    if debug:
                        st.json(dbg, expanded=False)
                msgs.append({"role": "assistant", "text": txt, "debug": dbg})

# ---------------------------------------------------------------- Runs
with tab_runs:
    reps = _runs_with("scorecard.json") or _runs_with("01_requirements.json")
    if not reps:
        st.info("No runs found in ./runs")
    else:
        pick = st.selectbox("Run", [str(p.relative_to(ROOT)) for p in reps])
        _show_run(ROOT / pick)