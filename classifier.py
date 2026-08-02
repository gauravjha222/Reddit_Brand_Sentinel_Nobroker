import re

from sentence_transformers import SentenceTransformer, util

from config import (
    CATEGORIES, EMBEDDING_MODEL_NAME, MIN_CONFIDENCE_MARGIN,
    MIN_CONFIDENCE_THRESHOLD, NOBROKER_REGEX_PATTERN,
)

NOBROKER_REGEX = re.compile(NOBROKER_REGEX_PATTERN, re.IGNORECASE)

_model = None
_category_embeddings = None


def _get_model():
    global _model
    if _model is None:
        print("Loading sentence-transformers model (first use only)...")
        _model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _model


def _get_category_embeddings():
    global _category_embeddings
    if _category_embeddings is None:
        model = _get_model()
        sentences = [CATEGORIES[c]["reference_sentence"] for c in CATEGORIES]
        embeddings = model.encode(sentences, convert_to_tensor=True)
        _category_embeddings = dict(zip(CATEGORIES.keys(), embeddings))
    return _category_embeddings


def has_nobroker_mention(text: str) -> bool:
    """The hard gate. Must pass before anything else runs."""
    if not text:
        return False
    return bool(NOBROKER_REGEX.search(text))


def _keyword_score(text: str, category: str) -> float:
    text_lower = text.lower()
    keywords = CATEGORIES[category]["keywords"]
    return 1.0 if any(kw in text_lower for kw in keywords) else 0.0


def classify(title: str, selftext: str):
    """
    Classify a single post. Returns a dict with the assigned category and
    scoring detail, or None if the post should be discarded (fails the
    nobroker gate, or no category clears the confidence bar cleanly).
    """
    full_text = f"{title or ''} {selftext or ''}".strip()

    if not has_nobroker_mention(full_text):
        return None

    model = _get_model()
    category_embeddings = _get_category_embeddings()
    post_embedding = model.encode(full_text[:2000], convert_to_tensor=True)

    scores = {}
    for category in CATEGORIES:
        kw_score = _keyword_score(full_text, category)
        sem_score = float(
            util.cos_sim(post_embedding, category_embeddings[category])[0][0]
        )
        # Clamp semantic score into 0-1 range defensively.
        sem_score = max(0.0, min(1.0, sem_score))
        combined = 0.5 * kw_score + 0.5 * sem_score
        scores[category] = {
            "keyword_score": kw_score,
            "semantic_score": round(sem_score, 4),
            "combined": combined,
        }

    ranked = sorted(scores.items(), key=lambda kv: kv[1]["combined"], reverse=True)
    best_category, best_scores = ranked[0]
    second_best_combined = ranked[1][1]["combined"] if len(ranked) > 1 else 0.0

    if best_scores["combined"] < MIN_CONFIDENCE_THRESHOLD:
        return None  # Nothing scored confidently enough.

    if (best_scores["combined"] - second_best_combined) < MIN_CONFIDENCE_MARGIN:
        return None  # Too ambiguous between top two categories.

    if best_scores["keyword_score"] == 1.0 and best_scores["semantic_score"] >= 0.45:
        method = "both"
    elif best_scores["keyword_score"] == 1.0:
        method = "keyword"
    else:
        method = "semantic"

    return {
        "category": best_category,
        "match_method": method,
        "keyword_score": best_scores["keyword_score"],
        "semantic_score": best_scores["semantic_score"],
        "confidence": round(best_scores["combined"], 4),
    }
