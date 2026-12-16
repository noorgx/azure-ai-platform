"""Search backends behind one interface. Production: Azure AI Search (hybrid keyword + vector,
private endpoint, managed identity). Local: Postgres with pgvector and full-text search, fused the
same way Azure AI Search fuses hybrid results (Reciprocal Rank Fusion, k=60)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from . import config

DIM = int(os.environ.get("EMBED_DIM", "1024"))


@dataclass
class Chunk:
    id: str
    doc: str
    title: str
    text: str
    vector: list[float] | None = None


class Search(Protocol):
    def ensure(self) -> None: ...
    def upsert(self, chunks: list[Chunk]) -> None: ...
    def query(self, text: str, vector: list[float], k: int = 5) -> list[Chunk]: ...


class LocalSearch:
    def __init__(self, url: str = config.DATABASE_URL):
        self.url = url

    def _conn(self):
        c = psycopg.connect(self.url, autocommit=True, row_factory=dict_row)
        register_vector(c)
        return c

    def ensure(self) -> None:
        with psycopg.connect(self.url, autocommit=True) as c:
            c.execute("CREATE EXTENSION IF NOT EXISTS vector")
        with self._conn() as c:
            c.execute(
                f"""CREATE TABLE IF NOT EXISTS chunks (
                    id text PRIMARY KEY, doc text NOT NULL, title text NOT NULL, text text NOT NULL,
                    embedding vector({DIM}) NOT NULL,
                    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || text)) STORED)"""
            )
            c.execute("CREATE INDEX IF NOT EXISTS chunks_tsv ON chunks USING gin (tsv)")
            c.execute("CREATE INDEX IF NOT EXISTS chunks_vec ON chunks USING hnsw (embedding vector_cosine_ops)")

    def upsert(self, chunks: list[Chunk]) -> None:
        with self._conn() as c, c.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks (id, doc, title, text, embedding) VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (id) DO UPDATE SET text = excluded.text, title = excluded.title, embedding = excluded.embedding",
                [(x.id, x.doc, x.title, x.text, x.vector) for x in chunks],
            )

    def query(self, text: str, vector: list[float], k: int = 5) -> list[Chunk]:
        with self._conn() as c:
            rows = c.execute(
                """WITH v AS (SELECT id, row_number() OVER (ORDER BY embedding <=> %(vec)s::vector) AS r
                              FROM chunks ORDER BY embedding <=> %(vec)s::vector LIMIT 50),
                        t AS (SELECT id, row_number() OVER (ORDER BY ts_rank_cd(tsv, q) DESC) AS r
                              FROM chunks, websearch_to_tsquery('english', %(text)s) q WHERE tsv @@ q LIMIT 50)
                   SELECT c.id, c.doc, c.title, c.text,
                          coalesce(1.0 / (60 + v.r), 0) + coalesce(1.0 / (60 + t.r), 0) AS score
                   FROM chunks c LEFT JOIN v ON v.id = c.id LEFT JOIN t ON t.id = c.id
                   WHERE v.id IS NOT NULL OR t.id IS NOT NULL
                   ORDER BY score DESC LIMIT %(k)s""",
                {"vec": vector, "text": text, "k": k},
            ).fetchall()
        return [Chunk(r["id"], r["doc"], r["title"], r["text"]) for r in rows]


class AzureSearch:
    """Azure AI Search with Entra ID auth (DefaultAzureCredential: the app's managed identity)."""

    def __init__(self, endpoint: str, index: str):
        from azure.identity import DefaultAzureCredential
        from azure.search.documents import SearchClient
        from azure.search.documents.indexes import SearchIndexClient

        cred = DefaultAzureCredential()
        self.index_name = index
        self.client = SearchClient(endpoint, index, cred)
        self.admin = SearchIndexClient(endpoint, cred)

    def ensure(self) -> None:
        from azure.search.documents.indexes.models import (
            HnswAlgorithmConfiguration,
            SearchableField,
            SearchField,
            SearchFieldDataType,
            SearchIndex,
            SimpleField,
            VectorSearch,
            VectorSearchProfile,
        )

        fields = [
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="doc", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="title", type=SearchFieldDataType.String),
            SearchableField(name="text", type=SearchFieldDataType.String),
            SearchField(
                name="vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=DIM,
                vector_search_profile_name="hnsw",
            ),
        ]
        vs = VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw-alg")],
            profiles=[VectorSearchProfile(name="hnsw", algorithm_configuration_name="hnsw-alg")],
        )
        self.admin.create_or_update_index(SearchIndex(name=self.index_name, fields=fields, vector_search=vs))

    def upsert(self, chunks: list[Chunk]) -> None:
        self.client.merge_or_upload_documents(
            [{"id": x.id, "doc": x.doc, "title": x.title, "text": x.text, "vector": x.vector} for x in chunks]
        )

    def query(self, text: str, vector: list[float], k: int = 5) -> list[Chunk]:
        from azure.search.documents.models import VectorizedQuery

        res = self.client.search(
            search_text=text,
            vector_queries=[VectorizedQuery(vector=vector, k_nearest_neighbors=50, fields="vector")],
            top=k,
        )
        return [Chunk(r["id"], r["doc"], r["title"], r["text"]) for r in res]


def backend() -> Search:
    if os.environ.get("AZURE_SEARCH_ENDPOINT"):
        return AzureSearch(os.environ["AZURE_SEARCH_ENDPOINT"], os.environ.get("AZURE_SEARCH_INDEX", "handbook"))
    return LocalSearch()
