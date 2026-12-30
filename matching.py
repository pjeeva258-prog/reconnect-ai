"""Local, explainable text matching. No external AI service or fabricated scores."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CATEGORIES = {
 "Books": ["book", "textbook", "novel", "notebook", "study material"],
 "Electronics": ["phone", "laptop", "computer", "charger", "lamp", "keyboard", "electronic"],
 "Furniture": ["table", "chair", "desk", "shelf", "bed", "sofa"],
 "Clothing": ["shirt", "dress", "clothes", "jacket", "uniform", "shoe"],
 "Bags": ["bag", "backpack", "school bag", "luggage"],
 "Household": ["utensil", "vessel", "cookware", "mixer", "fan", "household"],
 "Toys": ["toy", "game", "puzzle", "doll", "cycle"],
 "Other": []
}

def suggest_category(text):
    value = (text or "").lower()
    for category, words in CATEGORIES.items():
        if any(word in value for word in words):
            return category
    return "Other"

def rank_items(query, items):
    """Return (item, 0..100 score) sorted by TF-IDF cosine similarity."""
    if not items:
        return []
    documents = [query or ""] + [
        " ".join(str(item.get(k, "") if isinstance(item, dict) else item[k] or "")
                 for k in ("title", "description", "category", "location"))
        for item in items
    ]
    # Word + character features make short user phrases more robust.
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform(documents)
        scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()
    except ValueError:
        scores = [0.0] * len(items)
    ranked = [(item, round(float(score) * 100, 1)) for item, score in zip(items, scores)]
    return sorted(ranked, key=lambda pair: pair[1], reverse=True)

def likely_duplicates(title, description, items, threshold=48):
    query = (title or "") + " " + (description or "")
    matches = rank_items(query, items)
    return [(item, score) for item, score in matches if score >= threshold]
