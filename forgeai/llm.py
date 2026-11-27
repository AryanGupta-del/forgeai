"""One LLM client for every stage. Providers: groq (default), ollama (local), mock (offline smoke test)."""
import os, json, time, threading, urllib.request, urllib.error
from .util import extract_json

STATS = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "seconds": 0.0}
_lock = threading.Lock()


class LLMError(Exception):
    pass


def over_budget(max_calls):
    return max_calls is not None and STATS["calls"] >= max_calls


class LLM:
    def __init__(self, role="gen"):
        self.role = role                      # "gen" (factory + agent) or "judge"
        self.provider = os.getenv("FORGE_PROVIDER", "groq").lower()
        if self.provider == "groq":
            self.url = "https://api.groq.com/openai/v1/chat/completions"
            self.key = os.getenv("GROQ_API_KEY", "")
            dflt = {"gen": "llama-3.1-8b-instant", "judge": "llama-3.3-70b-versatile"}[role]
        elif self.provider == "ollama":
            self.url = os.getenv("OLLAMA_URL", "http://localhost:11434") + "/v1/chat/completions"
            self.key = "ollama"
            dflt = {"gen": "llama3.2:3b", "judge": "qwen2.5:7b"}[role]
        elif self.provider == "openai":      # any OpenAI-compatible endpoint (Gemini, Cerebras, OpenRouter, ...)
            base = os.getenv("FORGE_BASE_URL", "").rstrip("/")
            if not base:
                raise LLMError("FORGE_BASE_URL is not set (e.g. https://generativelanguage.googleapis.com/v1beta/openai)")
            self.url = base + "/chat/completions"
            self.key = os.getenv("FORGE_API_KEY", "")
            dflt = {"gen": "", "judge": ""}[role]
        elif self.provider == "mock":
            self.url, self.key, dflt = "", "", "mock"
        else:
            raise LLMError(f"unknown FORGE_PROVIDER={self.provider}")
        self.model = os.getenv("FORGE_MODEL" if role == "gen" else "FORGE_JUDGE_MODEL", dflt)
        if self.provider == "groq" and not self.key:
            raise LLMError("GROQ_API_KEY is not set (see .env.example)")
        if self.provider == "openai" and (not self.key or not self.model):
            raise LLMError("provider=openai needs FORGE_API_KEY, FORGE_MODEL and FORGE_JUDGE_MODEL")

    def chat(self, system, user, temperature=0.2, max_tokens=900, json_mode=False, mock=None):
        if self.provider == "mock":
            with _lock:
                STATS["calls"] += 1
            return mock if isinstance(mock, str) else json.dumps(mock)
        body = {"model": self.model, "temperature": temperature, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"
        if "gpt-oss" in self.model or "qwen" in self.model:
            body["max_tokens"] = max_tokens + 2000   # thinking tokens count toward the limit
        for attempt in range(6):
            t0 = time.time()
            req = urllib.request.Request(self.url, json.dumps(body).encode(), {
                "Content-Type": "application/json", "Authorization": f"Bearer {self.key}",
                "User-Agent": "forgeai/1.0"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = json.load(r)
                u = data.get("usage", {})
                with _lock:
                    STATS["calls"] += 1
                    STATS["prompt_tokens"] += u.get("prompt_tokens", 0)
                    STATS["completion_tokens"] += u.get("completion_tokens", 0)
                    STATS["seconds"] += time.time() - t0
                return data["choices"][0]["message"]["content"] or ""
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="ignore")[:200]
                if e.code == 400 and ("response_format" in body or "reasoning_effort" in body):
                    body.pop("response_format", None)
                    body.pop("reasoning_effort", None)
                    continue
                if e.code in (429, 500, 502, 503):
                    print(f"  [llm] HTTP {e.code} attempt {attempt+1}/6: {detail}", flush=True)
                    time.sleep(min(30, 2 ** attempt * 2))
                    continue
                raise LLMError(f"HTTP {e.code}: {detail}")
            except (urllib.error.URLError, TimeoutError) as e:
                print(f"  [llm] network error attempt {attempt+1}/6: {e}", flush=True)
                time.sleep(2 ** attempt)
        raise LLMError("LLM call failed after retries")

    def json_call(self, system, user="Reply with the JSON object only.", mock=None, retries=2, **kw):
        """Call the model and parse JSON; re-ask with a stricter instruction if parsing fails."""
        if self.provider == "mock":
            self.chat(system, user, mock=mock)
            return mock
        msg = user
        for _ in range(retries + 1):
            obj = extract_json(self.chat(system, msg, json_mode=True, **kw))
            if obj is not None:
                return obj
            msg = user + "\n\nYour previous reply was not valid JSON. Reply with ONLY one valid JSON object."
        raise LLMError("model did not return valid JSON")
