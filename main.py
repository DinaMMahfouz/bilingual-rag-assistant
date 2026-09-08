import logging
from fastapi import FastAPI
import inngest
import inngest.fast_api
import anthropic
import uuid
from dotenv import load_dotenv
import os
import datetime
import json
from pathlib import Path
from data_loader import load_and_chunk_pdf, embed_text
from vector_db import QdrantStorage
from custom_types import RAGChunkANdSrc, RAGUpsertResult, RAGSearchResult, RAGQueryResult, ConversationTurn
from conversation import ConversationMemory
from language import detect_language, LANGUAGE_NAMES

load_dotenv()

# gpt-4o-mini's Inngest "ai" adapter doesn't have an Anthropic equivalent
# right now, so we call the Anthropic SDK directly inside a step.run —
# this keeps the call as an observable, retryable Inngest step without
# depending on inngest's built-in provider support.
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5")
anthropic_client = anthropic.Anthropic()

inngest_client=inngest.Inngest(app_id='rag_app',is_production=False, logger=logging.getLogger("uvicorn"), serializer=inngest.PydanticSerializer())

app = FastAPI()

@inngest_client.create_function(
    fn_id="RAG: Ingest PDF", trigger= inngest.TriggerEvent(event="rag/ingest_pdf"))

async def rag_ingest_pdf(ctx:inngest.Context):
    def _load(ctx:inngest.Context) -> RAGChunkANdSrc:
        pdf_path=ctx.event.data["pdf_path"]
        source_id=ctx.event.data.get("source_id", pdf_path)
        chunks=load_and_chunk_pdf(pdf_path)
        return RAGChunkANdSrc(chunk=chunks,source_id=source_id)
    
    def _upsert(chunk_and_src= RAGChunkANdSrc) -> RAGUpsertResult:
        chunks=chunk_and_src.chunk
        source_id=chunk_and_src.source_id
        vecs=embed_text(chunks, input_type="document")
        ids=[str(uuid.uuid5(uuid.NAMESPACE_DNS,f"{source_id}-{i}")) for i in range(len(chunks))]
        payloads=[{"text":chunks[i],"source_id":source_id} for i in range(len(chunks))]
        QdrantStorage().upsert(ids,vecs,payloads)
        return RAGUpsertResult(ingested=len(chunks))
    
    
    chunks_and_sources =  await ctx.step.run("load-and-chunk", lambda:_load(ctx), output_type=RAGChunkANdSrc)
    ingested=await ctx.step.run("embed-and-upsert", lambda:_upsert(chunks_and_sources), output_type=RAGUpsertResult)
    return ingested.model_dump()

@inngest_client.create_function(
    fn_id="RAG: Query PDF", trigger= inngest.TriggerEvent(event="rag/query_pdf_ai"))
async def rag_query_pdf_ai(ctx:inngest.Context):
    def _search(query_text: str, top_k:int=5) -> RAGSearchResult:
        # Voyage's multilingual embeddings put Arabic and English text in
        # the same vector space, so an Arabic question can retrieve
        # English-source chunks and vice versa — no separate index or
        # translation step needed for retrieval itself.
        query_vector=embed_text([query_text], input_type="query")[0]
        store=QdrantStorage()
        found=store.search(query_vector,top_k)
        return RAGSearchResult(contexts=found["contexts"],sources=found["sources"])

    def _condense_question(question: str, history_messages: list[dict]) -> str:
        """Rewrite a follow-up like 'what about last year?' into a
        standalone question before it's used for retrieval. Without this,
        vague follow-ups embed poorly and pull back irrelevant chunks —
        the search step only ever sees one string, it has no memory of
        its own."""
        history_block = "\n".join(f"{t['role']}: {t['content']}" for t in history_messages)
        response = anthropic_client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=200,
            system=(
                "Rewrite the latest user question as a fully standalone question by "
                "resolving pronouns and references using the conversation history. "
                "Keep it in the same language as the original question. Be literal and "
                "make minimal changes beyond resolving references — do not add "
                "assumptions or elaborate. Return only the rewritten question, nothing else."
            ),
            messages=[{
                "role": "user",
                "content": f"Conversation so far:\n{history_block}\n\nLatest question: {question}",
            }],
        )
        return "".join(b.text for b in response.content if b.type == "text").strip()

    def _answer(question: str, contexts: list[str], history_messages: list[dict], language: str) -> str:
        lang_name = LANGUAGE_NAMES[language]
        context_block = "\n\n".join(f"- {c}" for c in contexts)
        user_content = (
            "Use the following context to answer the question. If the context "
            "does not contain the answer, say so rather than guessing.\n\n"
            f"Context:\n{context_block}\n\nQuestion: {question}"
        )
        response = anthropic_client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=1020,
            system=(
                "You answer questions using the provided document context. Be "
                "precise and grounded rather than speculative — stick closely to "
                "what the context actually supports. "
                f"Always reply in {lang_name}, regardless of what language the "
                "source context is written in — translate and synthesize as "
                "needed. If the context does not contain the answer, say so "
                f"clearly in {lang_name} rather than guessing. Stay consistent "
                "with the earlier turns of this conversation."
            ),
            messages=history_messages + [{"role": "user", "content": user_content}],
        )
        return "".join(block.text for block in response.content if block.type == "text").strip()

    question=ctx.event.data["question"]
    top_k=int(ctx.event.data.get("top_k",5))
    raw_history=ctx.event.data.get("history", [])

    language = detect_language(question)
    memory = ConversationMemory.from_history(anthropic_client, ANTHROPIC_MODEL, raw_history)

    if memory.as_messages():
        search_query = await ctx.step.run(
            "condense-question", lambda: _condense_question(question, memory.as_messages()), output_type=str
        )
    else:
        search_query = question

    found=await ctx.step.run("embed-and-search", lambda:_search(search_query,top_k), output_type=RAGSearchResult)
    answer=await ctx.step.run(
        "llm-answer",
        lambda: _answer(question, found.contexts, memory.as_messages(), language),
        output_type=str,
    )

    memory.add_turn("user", question)
    memory.add_turn("assistant", answer)

    result = RAGQueryResult(
        answer=answer,
        sources=found.sources,
        num_contexts=len(found.contexts),
        language=language,
        history=[ConversationTurn(**t) for t in memory.as_messages()],
    ).model_dump()

    output_dir = Path(__file__).resolve().parent / ".run_outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / f"{ctx.event.id}.json").write_text(
        json.dumps(result),
        encoding="utf-8",
    )
    return result


inngest.fast_api.serve(
    app,
    inngest_client,
    [rag_ingest_pdf, rag_query_pdf_ai],
)
