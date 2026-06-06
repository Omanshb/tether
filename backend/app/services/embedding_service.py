"""
Voyage AI embedding service for semantic search over patient history.

Uses MongoDB Atlas Vector Search for similarity queries.
Enables retrieving relevant patient context before calls.
"""
import httpx
from typing import List, Dict, Any, Optional
from datetime import datetime
from bson import ObjectId

from app.config import settings
from app.db.mongodb import get_embeddings_collection, get_database


class EmbeddingService:
    """
    Service for generating embeddings using Voyage AI
    and storing/searching them in MongoDB Atlas Vector Search.
    
    Use cases:
    - Store call summaries as embeddings
    - Store patient notes as embeddings  
    - Retrieve relevant history before calls
    - Find similar patient cases
    """
    
    VOYAGE_API_URL = "https://api.voyageai.com/v1/embeddings"
    MODEL = "voyage-3"
    DIMENSIONS = 1024  # voyage-3 outputs 1024 dimensions
    
    # Vector search index name (must match MongoDB Atlas configuration)
    VECTOR_INDEX_NAME = "vector_index"
    
    def __init__(self):
        self.api_key = settings.VOYAGE_API_KEY
    
    async def embed_text(self, text: str) -> Optional[List[float]]:
        """
        Generate embedding for a single text using Voyage AI.
        
        Args:
            text: Text to embed (will be truncated if too long)
            
        Returns:
            List of floats representing the embedding, or None if failed
        """
        if not text or not self.api_key:
            return None
        
        # Truncate to max context length (~8000 tokens for voyage-3)
        text = text[:32000]  # Rough character limit
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.VOYAGE_API_URL,
                    json={
                        "model": self.MODEL,
                        "input": [text],
                        "input_type": "document"
                    },
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    print(f"⚠️ Voyage AI error: {response.status_code} - {response.text[:200]}")
                    return None
                
                result = response.json()
                embeddings = result.get("data", [])
                
                if embeddings and len(embeddings) > 0:
                    return embeddings[0].get("embedding")
                
                return None
                
        except Exception as e:
            print(f"⚠️ Error generating embedding: {str(e)}")
            return None
    
    async def embed_texts(self, texts: List[str]) -> List[Optional[List[float]]]:
        """
        Generate embeddings for multiple texts in a batch.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embeddings (same order as input), None for failed items
        """
        if not texts or not self.api_key:
            return [None] * len(texts)
        
        # Truncate each text
        truncated_texts = [t[:32000] for t in texts]
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.VOYAGE_API_URL,
                    json={
                        "model": self.MODEL,
                        "input": truncated_texts,
                        "input_type": "document"
                    },
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    timeout=60.0
                )
                
                if response.status_code != 200:
                    print(f"⚠️ Voyage AI batch error: {response.status_code}")
                    return [None] * len(texts)
                
                result = response.json()
                embeddings_data = result.get("data", [])
                
                # Sort by index and extract embeddings
                embeddings = [None] * len(texts)
                for item in embeddings_data:
                    idx = item.get("index", 0)
                    if idx < len(embeddings):
                        embeddings[idx] = item.get("embedding")
                
                return embeddings
                
        except Exception as e:
            print(f"⚠️ Error in batch embedding: {str(e)}")
            return [None] * len(texts)
    
    async def embed_query(self, query: str) -> Optional[List[float]]:
        """
        Generate embedding for a search query.
        Uses 'query' input_type for better retrieval performance.
        
        Args:
            query: Search query text
            
        Returns:
            Query embedding vector
        """
        if not query or not self.api_key:
            return None
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.VOYAGE_API_URL,
                    json={
                        "model": self.MODEL,
                        "input": [query[:8000]],
                        "input_type": "query"  # Optimized for retrieval
                    },
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    },
                    timeout=30.0
                )
                
                if response.status_code != 200:
                    return None
                
                result = response.json()
                embeddings = result.get("data", [])
                
                if embeddings:
                    return embeddings[0].get("embedding")
                
                return None
                
        except Exception as e:
            print(f"⚠️ Error generating query embedding: {str(e)}")
            return None
    
    async def store_embedding(
        self,
        patient_id: str,
        source_type: str,
        source_id: str,
        content: str,
        embedding: Optional[List[float]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Store a document and its embedding in MongoDB for vector search.
        
        Args:
            patient_id: Associated patient ID
            source_type: Type of content ("call_summary", "note", "symptom")
            source_id: ID of the source document (call_id, note_id, etc.)
            content: Text content that was embedded
            embedding: Pre-computed embedding (will generate if not provided)
            metadata: Additional metadata to store
            
        Returns:
            ID of the stored embedding document
        """
        collection = get_embeddings_collection()
        
        # Generate embedding if not provided
        if embedding is None:
            embedding = await self.embed_text(content)
            if embedding is None:
                print(f"⚠️ Failed to generate embedding for {source_type}:{source_id}")
                return None
        
        doc = {
            "patient_id": patient_id,
            "source_type": source_type,
            "source_id": source_id,
            "content": content[:5000],  # Store truncated content for reference
            "embedding": embedding,
            "metadata": metadata or {},
            "created_at": datetime.utcnow()
        }
        
        try:
            result = await collection.insert_one(doc)
            print(f"✅ Stored embedding for {source_type}:{source_id}")
            return str(result.inserted_id)
        except Exception as e:
            print(f"⚠️ Error storing embedding: {str(e)}")
            return None
    
    async def search_similar(
        self,
        patient_id: Optional[str],
        query: str,
        limit: int = 5,
        source_types: Optional[List[str]] = None,
        min_score: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Search for similar content using MongoDB Atlas Vector Search.
        
        Args:
            patient_id: Filter to specific patient (None for all patients)
            query: Search query text
            limit: Maximum results to return
            source_types: Filter by source types (e.g., ["call_summary", "note"])
            min_score: Minimum similarity score (0-1)
            
        Returns:
            List of matching documents with similarity scores
        """
        # Generate query embedding
        query_embedding = await self.embed_query(query)
        if query_embedding is None:
            return []
        
        return await self.search_by_vector(
            patient_id=patient_id,
            query_vector=query_embedding,
            limit=limit,
            source_types=source_types,
            min_score=min_score
        )
    
    async def search_by_vector(
        self,
        query_vector: List[float],
        patient_id: Optional[str] = None,
        limit: int = 5,
        source_types: Optional[List[str]] = None,
        min_score: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Search using a pre-computed embedding vector.
        
        Uses MongoDB Atlas $vectorSearch aggregation pipeline.
        """
        db = get_database()
        collection = db["embeddings"]
        
        # Build the filter
        filter_conditions = {}
        if patient_id:
            filter_conditions["patient_id"] = patient_id
        if source_types:
            filter_conditions["source_type"] = {"$in": source_types}
        
        # Build vector search pipeline
        pipeline = [
            {
                "$vectorSearch": {
                    "index": self.VECTOR_INDEX_NAME,
                    "path": "embedding",
                    "queryVector": query_vector,
                    "numCandidates": limit * 10,
                    "limit": limit
                }
            },
            {
                "$project": {
                    "patient_id": 1,
                    "source_type": 1,
                    "source_id": 1,
                    "content": 1,
                    "metadata": 1,
                    "created_at": 1,
                    "score": {"$meta": "vectorSearchScore"}
                }
            }
        ]
        
        # Add filter stage if needed
        if filter_conditions:
            pipeline.insert(1, {"$match": filter_conditions})
        
        # Add score filter
        pipeline.append({"$match": {"score": {"$gte": min_score}}})
        
        try:
            results = []
            async for doc in collection.aggregate(pipeline):
                doc["_id"] = str(doc["_id"])
                results.append(doc)
            
            return results
            
        except Exception as e:
            # If vector search fails (index not configured), fall back to text match
            print(f"⚠️ Vector search failed (index may not be configured): {str(e)}")
            return await self._fallback_text_search(patient_id, source_types, limit)
    
    async def _fallback_text_search(
        self,
        patient_id: Optional[str],
        source_types: Optional[List[str]],
        limit: int
    ) -> List[Dict[str, Any]]:
        """Fallback to basic text search when vector search is unavailable"""
        collection = get_embeddings_collection()
        
        query = {}
        if patient_id:
            query["patient_id"] = patient_id
        if source_types:
            query["source_type"] = {"$in": source_types}
        
        results = []
        cursor = collection.find(query).sort("created_at", -1).limit(limit)
        
        async for doc in cursor:
            doc["_id"] = str(doc["_id"])
            doc["score"] = 0.5  # Default score for fallback
            results.append(doc)
        
        return results
    
    async def get_patient_context(
        self,
        patient_id: str,
        query: Optional[str] = None,
        limit: int = 5
    ) -> str:
        """
        Retrieve relevant patient history context for call preparation.
        
        Args:
            patient_id: Patient to get context for
            query: Optional query to focus the search (e.g., "pain management")
            limit: Number of relevant items to retrieve
            
        Returns:
            Formatted string with relevant patient history
        """
        if query:
            results = await self.search_similar(
                patient_id=patient_id,
                query=query,
                limit=limit,
                source_types=["call_summary", "note"]
            )
        else:
            # Get recent history without semantic search
            results = await self._fallback_text_search(
                patient_id=patient_id,
                source_types=["call_summary", "note"],
                limit=limit
            )
        
        if not results:
            return "No previous history available."
        
        context_parts = []
        for i, doc in enumerate(results, 1):
            source_type = doc.get("source_type", "unknown")
            content = doc.get("content", "")[:500]
            created = doc.get("created_at", "unknown date")
            
            if isinstance(created, datetime):
                created = created.strftime("%Y-%m-%d")
            
            context_parts.append(f"{i}. [{source_type.upper()}] ({created}): {content}")
        
        return "\n\n".join(context_parts)
    
    async def delete_patient_embeddings(self, patient_id: str) -> int:
        """
        Delete all embeddings for a patient.
        
        Args:
            patient_id: Patient whose embeddings to delete
            
        Returns:
            Number of deleted documents
        """
        collection = get_embeddings_collection()
        
        try:
            result = await collection.delete_many({"patient_id": patient_id})
            return result.deleted_count
        except Exception as e:
            print(f"⚠️ Error deleting embeddings: {str(e)}")
            return 0


# Singleton instance
embedding_service = EmbeddingService()
