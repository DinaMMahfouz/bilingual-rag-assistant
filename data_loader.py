import voyageai
from llama_index.readers.file import PDFReader
from llama_index.core.node_parser import SentenceSplitter
from dotenv import load_dotenv


load_dotenv()

client = voyageai.Client()
EMBEDDING_MODEL = "voyage-multilingual-2"  # strong Arabic + English support
EMBEDDING_DIM = 1024

# SentenceSplitter operates on whitespace/punctuation boundaries, which is
# tokenizer-agnostic enough to work reasonably on Arabic text, but it was
# tuned against English sentence structure. Keep an eye on chunk quality
# once we run this against a real Arabic PDF (see bilingual handling task).
spliter = SentenceSplitter(chunk_size=1000, chunk_overlap=200)


def load_and_chunk_pdf(path: str):
    docs = PDFReader().load_data(file=path)
    texts = [d.text for d in docs if getattr(d, "text", None)]
    chunks = []
    for t in texts:
        chunks.extend(spliter.split_text(t))
    return chunks


def embed_text(texts: list[str], input_type: str = "document") -> list[list[float]]:
    """input_type must be 'document' when embedding chunks for storage,
    and 'query' when embedding a user question for search — Voyage's
    multilingual model uses this to optimize each side of retrieval
    differently, and mismatching it quietly degrades search quality."""
    result = client.embed(texts, model=EMBEDDING_MODEL, input_type=input_type)
    return result.embeddings
