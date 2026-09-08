import asyncio
import json
import time
from pathlib import Path

import inngest
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(page_title="Bilingual RAG Assistant", page_icon="📄", layout="centered")

RTL_STYLE = """
<div dir="rtl" style="text-align:right; font-family: 'Segoe UI', Tahoma, sans-serif;">
{content}
</div>
"""


# ---------------------------------------------------------------------------
# Inngest plumbing (unchanged in shape from the original PDF Ingest app —
# events fire into the FastAPI/Inngest backend in main.py, and we poll the
# same .run_outputs/<event_id>.json file the workflow writes on completion)
# ---------------------------------------------------------------------------


@st.cache_resource
def get_inngest_client() -> inngest.Inngest:
    return inngest.Inngest(app_id="rag_app", is_production=False)


def save_uploaded_pdf(file) -> Path:
    uploads_dir = Path("uploads")
    uploads_dir.mkdir(parents=True, exist_ok=True)
    file_path = uploads_dir / file.name
    file_path.write_bytes(file.getbuffer())
    return file_path


async def send_rag_ingest_event(pdf_path: Path) -> None:
    client = get_inngest_client()
    await client.send(
        inngest.Event(
            name="rag/ingest_pdf",
            data={"pdf_path": str(pdf_path.resolve()), "source_id": pdf_path.name},
        )
    )


async def send_rag_query_event(question: str, top_k: int, history: list[dict]) -> str:
    client = get_inngest_client()
    result = await client.send(
        inngest.Event(
            name="rag/query_pdf_ai",
            data={"question": question, "top_k": top_k, "history": history},
        )
    )
    return result[0]


def _inngest_api_base() -> str:
    import os
    return os.getenv("INNGEST_API_BASE", "http://127.0.0.1:8288/v1")


def fetch_runs(event_id: str) -> list[dict]:
    resp = requests.get(f"{_inngest_api_base()}/events/{event_id}/runs")
    resp.raise_for_status()
    return resp.json().get("data", [])


def wait_for_run_output(event_id: str, timeout_s: float = 120.0, poll_interval_s: float = 0.5) -> dict:
    start = time.time()
    last_status = None
    output_path = Path(__file__).resolve().parent / ".run_outputs" / f"{event_id}.json"
    while True:
        if output_path.exists():
            return json.loads(output_path.read_text(encoding="utf-8"))
        runs = fetch_runs(event_id)
        if runs:
            status = runs[0].get("status")
            last_status = status or last_status
            if status in ("Failed", "Cancelled"):
                raise RuntimeError(f"Function run {status}")
        if time.time() - start > timeout_s:
            raise TimeoutError(f"Timed out waiting for run output (last status: {last_status})")
        time.sleep(poll_interval_s)


# ---------------------------------------------------------------------------
# UI state
# ---------------------------------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []  # what's shown on screen: {"role", "content", "language", "sources"}
if "history" not in st.session_state:
    st.session_state.history = []  # what's sent back to the backend for conversation memory: {"role", "content"}

st.title("📄💬 Bilingual RAG Assistant")
st.caption("Ask questions in Arabic or English — the assistant answers in whichever language you ask in, grounded in your uploaded documents.")

with st.sidebar:
    st.subheader("Upload a document")
    uploaded = st.file_uploader("Choose a PDF", type=["pdf"], accept_multiple_files=False)
    if uploaded is not None:
        with st.spinner("Uploading and triggering ingestion..."):
            path = save_uploaded_pdf(uploaded)
            asyncio.run(send_rag_ingest_event(path))
            time.sleep(0.3)
        st.success(f"Ingesting: {path.name}")
        st.caption("Give it a few seconds to finish chunking + embedding before asking about it.")

    st.divider()
    top_k = st.number_input("Chunks to retrieve", min_value=1, max_value=20, value=5, step=1)

    if st.session_state.messages:
        st.metric("Turns in memory", len(st.session_state.history) // 2)

    if st.button("Reset conversation"):
        st.session_state.messages = []
        st.session_state.history = []
        st.rerun()


# ---------------------------------------------------------------------------
# Chat log
# ---------------------------------------------------------------------------

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message.get("language") == "ar":
            st.markdown(RTL_STYLE.format(content=message["content"]), unsafe_allow_html=True)
        else:
            st.markdown(message["content"])
        if message.get("sources"):
            st.caption("Sources: " + ", ".join(message["sources"]))

question = st.chat_input("Ask a question... / اطرح سؤالاً...")

if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching your documents..."):
            try:
                event_id = asyncio.run(
                    send_rag_query_event(question.strip(), int(top_k), st.session_state.history)
                )
                output = wait_for_run_output(event_id)
            except Exception as e:
                st.error(f"Something went wrong: {e}")
                st.stop()

        answer = output.get("answer", "")
        sources = output.get("sources", [])
        language = output.get("language", "en")

        if language == "ar":
            st.markdown(RTL_STYLE.format(content=answer or "(لا توجد إجابة)"), unsafe_allow_html=True)
        else:
            st.markdown(answer or "(No answer)")
        if sources:
            st.caption("Sources: " + ", ".join(sources))

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "language": language, "sources": sources}
    )
    # the backend already trims this to its own token budget — just carry
    # forward whatever it handed back
    st.session_state.history = output.get("history", st.session_state.history)
