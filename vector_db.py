from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct


class QdrantStorage:
    def __init__(self, url="http://localhost:6333",collection="docs",dim=1024):
        self.client = QdrantClient(url, timeout=30)
        self.collection = collection
        self.dim = dim
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=self.dim,
                    distance=Distance.COSINE
                )
            )   
    def upsert(self,ids,vectors,payloads):
        points = [PointStruct(id=ids[i],vector=vectors[i],payload=payloads[i]) for i in range(len(ids))]
        self.client.upsert(self.collection,points=points)
    def search(self,query,top_k=5):
        results = self.client.query_points(
            collection_name=self.collection,
            query=query,
            with_payload=True,
            limit=top_k,
        ).points
        contexts=[]
        sources=set()
        
        for r in results:
            payload= getattr(r,"payload",None) or {}
            text = payload.get("text","")
            source = payload.get("source_id","")
            if text:
                contexts.append(text)
            if source:
                sources.add(source)

        return {"contexts":contexts,"sources":list(sources)}
