"""Dependency-free BM25 retriever. Also reports idf-weighted query-term coverage (0..1),
which the factory uses as an interpretable 'is this question answerable from the docs?' signal."""
import math
from collections import Counter
from .util import toks, stem, STOP


def qtoks(s):
    return [stem(t) for t in toks(s) if t not in STOP]


class BM25:
    def __init__(self, chunks, k1=1.5, b=0.75):
        self.chunks, self.k1, self.b = chunks, k1, b
        self.tf = [Counter(qtoks(c.text + " " + c.doc)) for c in chunks]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = (sum(self.len) / max(1, len(chunks))) or 1
        self.N = len(chunks)
        self.df = Counter()
        for t in self.tf:
            self.df.update(t.keys())

    def idf(self, t):
        n = self.df.get(t, 0)
        return math.log(1 + (self.N - n + 0.5) / (n + 0.5))

    def search(self, query, k=4):
        """Returns [(bm25_score, coverage, chunk)] best first."""
        qt = set(qtoks(query))
        total = sum(self.idf(t) for t in qt) or 1.0
        out = []
        for i, c in enumerate(self.chunks):
            tf, score, cov = self.tf[i], 0.0, 0.0
            for t in qt:
                if t in tf:
                    f = tf[t]
                    score += self.idf(t) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
                    cov += self.idf(t)
            if score > 0:
                out.append((score, cov / total, c))
        out.sort(key=lambda x: -x[0])
        return out[:k]
