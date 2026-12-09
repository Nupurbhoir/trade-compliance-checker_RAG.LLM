"""Retrieval over the compliance guides, using LangChain loaders and splitters when installed."""
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from compliance.tools import DATA

GUIDES = DATA / "guides"


def load_chunks() -> list[tuple[str, str]]:
    """Return (reference, text) chunks, one per '##' section."""
    try:
        from langchain_community.document_loaders import DirectoryLoader, TextLoader
        from langchain_text_splitters import MarkdownHeaderTextSplitter
    except ImportError:
        chunks = []
        for path in sorted(GUIDES.glob("*.md")):
            for part in path.read_text(encoding="utf-8").split("\n## ")[1:]:
                title, _, body = part.partition("\n")
                chunks.append((f"{path.name} > {title.strip()}", body.strip()))
        return chunks
    loader = DirectoryLoader(str(GUIDES), glob="*.md", loader_cls=TextLoader, loader_kwargs={"encoding": "utf-8"})
    splitter = MarkdownHeaderTextSplitter([("##", "section")])
    chunks = []
    for doc in loader.load():
        name = doc.metadata["source"].replace("\\", "/").split("/")[-1]
        for piece in splitter.split_text(doc.page_content):
            if "section" in piece.metadata:
                chunks.append((f"{name} > {piece.metadata['section']}", piece.page_content))
    return sorted(chunks)


@lru_cache
def _index():
    chunks = load_chunks()
    vectoriser = TfidfVectorizer(stop_words="english")
    return chunks, vectoriser, vectoriser.fit_transform([f"{r} {t}" for r, t in chunks])


def search_guides(query: str, k: int = 2) -> list[dict]:
    chunks, vectoriser, matrix = _index()
    scores = cosine_similarity(vectoriser.transform([query]), matrix)[0]
    ranked = sorted(zip(scores, chunks), key=lambda x: -x[0])[:k]
    return [{"reference": ref, "text": text} for _, (ref, text) in ranked]
