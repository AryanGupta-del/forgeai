# ForgeAI - the agent that builds agents

Brief + document folder in -> tested agent definition + honest quality report out.
## 🚀 ForgeAI — Live Demo

**An AI Agent That Builds AI Agents**

🌐 **Live Application:** [Launch ForgeAI](https://forgeai-wt2epixwbbay8mw4gdwdhu.streamlit.app/)

🎥 **Video Demonstration:** [Watch ForgeAI on YouTube](https://youtu.be/u6Vj6gfFEIk)

📂 **Source Code:** [GitHub Repository](https://github.com/AryanGupta-del/forgeai)

### Project Demo

Explore ForgeAI through the live application or watch the complete video walkthrough to see how it builds, tests, and evaluates AI agents.
## Quick start (step by step)
1. `cp .env.example .env` and paste your free Groq key (https://console.groq.com). Python 3.9+, no installs needed
   (`pip install pypdf` only if your documents are PDFs).
2. Run the HR demo (about 5-15 min depending on rate limits; lower `--workers` if you see 429s):
   `python forge.py --brief demos/hr_policy/brief.txt --docs demos/hr_policy/docs --out runs/hr_policy`
3. Run the ship-spares demo:
   `python forge.py --brief demos/ship_spares/brief.txt --docs demos/ship_spares/docs --out runs/ship_spares`
4. Chat with a produced agent: `python chat.py runs/hr_policy/agent_definition.json --debug`
5. Commit the whole `runs/` folder (these are the assignment's evidence). At the review, run the same command on the unseen brief/folder.
   Add `--interactive` if you want to answer the clarifying questions yourself; the default is unattended.
6. No API key yet? `FORGE_PROVIDER=mock python forge.py ...` runs the full pipeline offline to prove the plumbing works (scores are meaningless).

## Pipeline
intake (<=5 questions) -> requirements -> groundability guard -> agent definition (+tool gate) -> generated eval set
-> judge -> classify failures -> targeted fix -> re-run (max 3, auto-revert if score drops) -> report.

## Output folder (per run)
01_requirements.json | 02_agent_definition_v0.json | 03_eval_set.json + 03_eval_generation_meta.json |
iterations/ (per-iteration definition + per-case results) | iteration_log.json | scorecard.json |
agent_definition.json (final) | final_results.json | report.md | run_stats.json | run_config.json
