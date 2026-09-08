import pydantic


class RAGChunkANdSrc(pydantic.BaseModel):
    chunk:list[str]
    source_id:str = None


class RAGUpsertResult(pydantic.BaseModel):
    ingested:int


class RAGSearchResult(pydantic.BaseModel):
    contexts:list[str]
    sources:list[str]


class ConversationTurn(pydantic.BaseModel):
    role: str  # "user" or "assistant"
    content: str


class RAGQueryResult(pydantic.BaseModel):
    answer:str
    sources:list[str]
    num_contexts:int
    language:str  # "ar" or "en" — detected from the question
    history:list[ConversationTurn]  # trimmed conversation, including this turn — pass back on the next call
