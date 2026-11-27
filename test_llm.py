from forge import load_env
load_env()
from forgeai.llm import LLM
for role in ("gen", "judge"):
    l = LLM(role)
    print(role, l.model, repr(l.chat("Reply with JSON only.", 'Return {"ok": true}', json_mode=True, max_tokens=500)))
