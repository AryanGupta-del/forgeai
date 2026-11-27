"""Small shared helpers: prompt loading, text normalisation, fact matching, JSON extraction."""
import re, json, pathlib

PROMPTS = pathlib.Path(__file__).parent / "prompts"
STOP = set("a an the of to in on for and or is are was were be been it this that with as at by from what "
           "which who how when where do does can i you we they my our your their any there if not no".split())


def prompt(name, **kw):
    """Load prompts/<name>.txt and replace <<key>> placeholders."""
    t = (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")
    for k, v in kw.items():
        t = t.replace(f"<<{k}>>", str(v))
    return t


def stem(t):
    for suf in ("ing", "ed", "s"):
        if len(t) > len(suf) + 2 and t.endswith(suf):
            t = t[: -len(suf)]
            break
    return t.rstrip("e") if len(t) > 3 else t


def toks(s):
    return re.findall(r"\d+(?:\.\d+)?|[a-z]+", (s or "").lower())


def norm(s):
    return " ".join(toks(s))


def fact_in(fact, text, thr=0.8):
    """True if >= thr of the fact's content words (stemmed) appear in text."""
    ft = [stem(t) for t in toks(fact) if t not in STOP]
    if not ft:
        return False
    tt = {stem(t) for t in toks(text)}
    return sum(t in tt for t in ft) / len(ft) >= thr


def numbers(s):
    out = set()
    for n in re.findall(r"\d[\d,]*\.?\d*", s or ""):
        n = n.replace(",", "").rstrip(".")
        if len(re.sub(r"\D", "", n)) >= 2:      # ignore single digits (list numbering, "1 day")
            out.add(n)
    return out


def extract_json(text):
    if not text:
        return None
    t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.M).strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    for o, c in (("{", "}"), ("[", "]")):
        i, j = t.find(o), t.rfind(c)
        if i != -1 and j > i:
            try:
                return json.loads(t[i:j + 1])
            except Exception:
                continue
    return None


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "agent"
