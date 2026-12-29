import os
import re
from functools import lru_cache
from threading import Lock

import faiss
from langsmith import traceable

from app.core.config import PROVIDER, ROOT
from app.services.llm_service import choose

THRESHOLD = float(os.getenv("RAG_THRESHOLD", "0.81"))
_lock = Lock()


def chunks():
    for name in ("faq.md", "pricing.md"):
        for section in (ROOT / "data" / name).read_text(encoding="utf8").split("\n## ")[1:]:
            title, queries, answer = section.strip().split("\n", 2)
            yield {
                "source": name + "#" + title.lower().replace(" ", "-"),
                "title": title,
                "queries": queries.split(" | "),
                "answer": answer,
            }


class Index:
    def __init__(self):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small"), device="cpu"
        )
        self.docs = list(chunks())
        passages = [
            "passage: " + d["title"] + ". " + " ".join(d["queries"]) + " " + d["answer"]
            for d in self.docs
        ]
        vectors = self.embed(passages)
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

    def embed(self, text):
        return self.model.encode(text, normalize_embeddings=True, show_progress_bar=False).astype(
            "float32"
        )

    def search(self, query, k=3):
        scores, ids = self.index.search(self.embed(["query: " + query]), min(k, len(self.docs)))
        return [{**self.docs[i], "score": round(float(s), 5)} for s, i in zip(scores[0], ids[0])]


@lru_cache(maxsize=1)
def index():
    return Index()


def relevant(question, hits, threshold):
    # E5 similarity alone is often high on unrelated service questions.
    return [
        d
        for d in hits
        if d["score"] >= threshold
        and any(
            re.search(r"(?<!\w)" + re.escape(tag) + r"(?!\w)", question.lower())
            for tag in d["queries"]
        )
    ]


@traceable(name="E5 FAISS retrieval", run_type="retriever")
def search(question):
    with _lock:
        return index().search(question)


@traceable(name="grounded answer")
def answer(question, threshold=THRESHOLD):
    hits = search(question)
    candidates = relevant(question, hits, threshold)
    total = bool(
        re.search(
            r"repair (?:cost|price|charges)|cost (?:of|to) repair|final (?:cost|price|quote)|कितना खर्च|kharcha|kitna lagega|repair.*(?:kitna|कितना|charge|estimate|total)|cost.*repair|fix.*cost",
            question.lower(),
        )
    )
    if total:
        candidates = [d for d in candidates if d["source"].startswith("pricing")]
    if PROVIDER == "groq" and candidates and not total:
        selected = choose(question, candidates)
        candidates = [d for d in candidates if d["source"] == selected]
    # Only return verbatim evidence. Any unresolved portion must go to support.
    unsupported = bool(
        re.search(
            r"discount|refund|insurance|coupon|delivery|spare part|installation|payment|credit card|upi|week[s]? of|how long|duration|international|brand|free repair|months|years",
            question.lower(),
        )
    )
    fallback = not candidates or total or unsupported
    response = candidates[0]["answer"] if candidates else ""
    if fallback:
        response += (
            (" " if response else "")
            + (
                "The final repair cost is unavailable."
                if total
                else "That information is unavailable."
            )
            + " I will refer this to a human."
        )
    return {
        "question": question,
        "answer": response,
        "fallback": fallback,
        "sources": [d["source"] for d in candidates[:1]],
        "threshold": threshold,
        "evidence": [{k: v for k, v in d.items() if k != "queries"} for d in hits],
    }


if __name__ == "__main__":
    for q in [
        "How much will the repair cost?",
        "What are your service hours?",
        "आपकी सेवा का समय क्या है?",
        "Aap kitne baje open hote ho?",
        "What is the inspection fee?",
        "Do you repair rockets?",
        "What is your refund policy?",
        "आपका विजिट चार्ज कितना है?",
        "When will the technician arrive?",
    ]:
        a = answer(q)
        print(q, a["sources"], [(d["title"], d["score"]) for d in a["evidence"]])
