"""Pure lookup functions over the demo data. The MCP server exposes these."""
import csv
import json
import os
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA = Path(__file__).parent / "data"

COUNTRY_ALIASES = {
    "usa": "united states", "us": "united states", "united states of america": "united states",
    "eu": "european union", "germany": "european union", "france": "european union",
    "netherlands": "european union", "italy": "european union", "spain": "european union",
    "uk": "united kingdom", "great britain": "united kingdom", "england": "united kingdom",
    "uae": "united arab emirates", "dubai": "united arab emirates",
    "dprk": "north korea", "islamic republic of iran": "iran",
}
# Countries the screener recognises. Anything else fails closed.
KNOWN_COUNTRIES = {
    "india", "china", "united states", "european union", "united kingdom", "united arab emirates",
    "japan", "south korea", "vietnam", "bangladesh", "sri lanka", "singapore", "brazil", "canada",
    "australia", "indonesia", "thailand", "malaysia", "mexico", "turkey", "switzerland",
    "iran", "north korea", "cuba",
}
LEGAL_SUFFIXES = {"llc", "ltd", "limited", "inc", "fze", "pvt", "private", "co", "company", "gmbh", "corp"}


def normalise_country(name: str) -> str:
    key = " ".join(re.sub(r"[^a-z ]", "", name.lower()).split())
    return COUNTRY_ALIASES.get(key, key)


@lru_cache
def hs_catalog() -> dict:
    with open(DATA / "hs_codes.csv", encoding="utf-8") as f:
        return {row["code"]: row for row in csv.DictReader(f)}


def citation_for(row: dict) -> str:
    code = row["code"]
    return f"HS 2022, Section {row['section']}, Chapter {row['chapter']}, Heading {code[:4]}, Subheading {code[:4]}.{code[4:]}"


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _analyse(text: str) -> list[str]:
    words = [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in ENGLISH_STOP_WORDS]
    return words + [f"{a} {b}" for a, b in zip(words, words[1:])]


@lru_cache
def _hs_index():
    rows = list(hs_catalog().values())
    vectoriser = TfidfVectorizer(analyzer=_analyse, sublinear_tf=True)
    matrix = vectoriser.fit_transform([f"{r['description']} {r['keywords']}" for r in rows])
    return rows, vectoriser, matrix


@lru_cache
def _embedding_index():
    from sentence_transformers import SentenceTransformer  # optional dependency
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    rows = list(hs_catalog().values())
    texts = [f"{r['description']}. {r['keywords']}" for r in rows]
    return rows, model, model.encode(texts, normalize_embeddings=True)


def search_hs_codes(description: str, top_k: int = 3) -> dict:
    """Rank HS codes: embeddings if USE_EMBEDDINGS=1, otherwise TF-IDF keyword similarity."""
    if os.getenv("USE_EMBEDDINGS") == "1":
        rows, model, matrix = _embedding_index()
        scores = matrix @ model.encode([description], normalize_embeddings=True)[0]
        floor = 0.3
    else:
        rows, vectoriser, matrix = _hs_index()
        scores = cosine_similarity(vectoriser.transform([description]), matrix)[0]
        floor = 0.08
    ranked = sorted(zip(scores, rows), key=lambda x: -x[0])[: max(1, top_k)]
    return {"candidates": [
        {"code": r["code"], "description": r["description"], "citation": citation_for(r),
         "score": round(min(float(s), 1.0), 3)}
        for s, r in ranked if s >= floor
    ]}


def _normalise_name(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", " ", name.lower()).split()
    return " ".join(w for w in words if w not in LEGAL_SUFFIXES)


def check_sanctions(parties: list[str], countries: list[str], description: str = "") -> dict:
    """Screen parties, countries and the free-text description. Potential matches count as hits."""
    data = json.loads((DATA / "sanctions.json").read_text(encoding="utf-8"))
    embargo = data["embargoed_countries"]
    hits = []
    for raw in countries:
        country = normalise_country(raw)
        if country in embargo:
            hits.append(f"Embargoed country '{raw}': {embargo[country]}")
        elif country not in KNOWN_COUNTRIES:
            hits.append(f"Unrecognised country '{raw}': cannot be screened, manual check required")
    text = f" {' '.join(re.sub(r'[^a-z ]', ' ', description.lower()).split())} "
    mentions = list(embargo) + [a for a, c in COUNTRY_ALIASES.items() if c in embargo]
    for term in mentions:
        if f" {term} " in text:
            hits.append(f"Description mentions embargoed destination '{term}'")
    for party in filter(None, parties):
        name = _normalise_name(party)
        if not name:
            hits.append(f"Party name '{party}' cannot be screened, manual check required")
            continue
        for entity in data["entities"]:
            for listed in [entity["name"], *entity["aliases"]]:
                target = _normalise_name(listed)
                ratio = SequenceMatcher(None, name, target).ratio()
                if ratio >= 0.85 or f" {target} " in f" {name} ":
                    hits.append(f"Party '{party}' matches {entity['id']} {entity['name']} (similarity {ratio:.2f})")
                    break
            else:
                continue
            break
        for country in embargo:
            if f" {country} " in f" {name} ":
                hits.append(f"Party name '{party}' refers to embargoed country '{country}'")
    return {"status": "failed" if hits else "clear", "hits": hits, "list_version": data["list_version"]}


def lookup_tariff(hs_code: str, destination: str, value_usd: float) -> dict:
    """Estimate duty and import tax. Returns found=False rather than guessing."""
    data = json.loads((DATA / "tariffs.json").read_text(encoding="utf-8"))
    row = hs_catalog().get(hs_code)
    dest = data["destinations"].get(normalise_country(destination))
    if row is None or dest is None:
        return {"found": False, "reason": f"No tariff data for HS {hs_code} to '{destination}'"}
    rate = float(row[dest["column"]])
    duty = value_usd * rate / 100
    tax = (value_usd + duty) * dest["import_tax_pct"] / 100
    return {"found": True, "tariff": {
        "hs_code": hs_code, "destination": normalise_country(destination), "duty_rate_pct": rate,
        "duty_usd": round(duty, 2), "import_tax_name": dest["import_tax_name"],
        "import_tax_usd": round(tax, 2), "total_usd": round(duty + tax, 2),
        "schedule_version": data["schedule_version"],
    }}
