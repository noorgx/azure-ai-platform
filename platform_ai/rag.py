"""The platform's sample app: questions over the company handbook with citations. All model calls
go through the AI gateway with the Azure OpenAI client, so the team's budget and metrics apply.
In Azure the app authenticates with its managed identity (an Entra token APIM validates); locally
with the team's subscription key."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from fastapi import FastAPI
from openai import AzureOpenAI
from pydantic import BaseModel

from .search import Chunk, backend

GATEWAY = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8040")
API_VERSION = "2024-10-21"


def client() -> AzureOpenAI:
    if os.environ.get("USE_MANAGED_IDENTITY") == "1":
        from azure.identity import DefaultAzureCredential, get_bearer_token_provider

        scope = os.environ.get("GATEWAY_SCOPE", "api://ai-gateway/.default")
        return AzureOpenAI(
            azure_endpoint=GATEWAY,
            api_version=API_VERSION,
            azure_ad_token_provider=get_bearer_token_provider(DefaultAzureCredential(), scope),
        )
    return AzureOpenAI(
        azure_endpoint=GATEWAY,
        api_version=API_VERSION,
        api_key=os.environ.get("TEAM_KEY", "team-handbook-local-key"),
        max_retries=2,
    )


SYSTEM = (
    "Answer from the handbook excerpts only. Quote the exact number or name from the excerpt. "
    "Cite the document id shown in brackets before the excerpt, for example [expenses]. If the excerpts do not contain the answer, say you do not know. Answer in one or two sentences."
)


def chunks_of(doc: str, text: str) -> list[Chunk]:
    title = text.splitlines()[0].lstrip("# ").strip()
    parts = re.split(r"\n## ", text)
    return [Chunk(f"{doc}-{i}", doc, title, p.strip()) for i, p in enumerate(parts) if p.strip()]


def embed(ai: AzureOpenAI, texts: list[str]) -> list[list[float]]:
    return [d.embedding for d in ai.embeddings.create(model="embed", input=texts).data]


def ingest(folder: Path) -> int:
    ai, s = client(), backend()
    s.ensure()
    chunks = [c for f in sorted(folder.glob("*.md")) for c in chunks_of(f.stem, f.read_text(encoding="utf-8"))]
    for i in range(0, len(chunks), 32):
        batch = chunks[i : i + 32]
        for c, v in zip(batch, embed(ai, [f"{c.title}\n{c.text}" for c in batch]), strict=True):
            c.vector = v
        s.upsert(batch)
    return len(chunks)


def ask(question: str, k: int = 4) -> dict:
    ai, s = client(), backend()
    t0 = time.perf_counter()
    hits = s.query(question, embed(ai, [question])[0], k)
    context = "\n\n".join(f"[{h.doc}] {h.title}\n{h.text}" for h in hits)
    r = ai.chat.completions.create(
        model="chat",
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Excerpts:\n{context}\n\nQuestion: {question}"},
        ],
        max_tokens=200,
        temperature=0,
        extra_body={"reasoning_effort": "none"},
    )
    return {
        "answer": r.choices[0].message.content,
        "sources": list(dict.fromkeys(h.doc for h in hits)),
        "usage": {"prompt": r.usage.prompt_tokens, "completion": r.usage.completion_tokens} if r.usage else None,
        "seconds": round(time.perf_counter() - t0, 2),
    }


app = FastAPI(title="Handbook assistant")


class Ask(BaseModel):
    question: str


@app.post("/ask")
def ask_route(body: Ask):
    return ask(body.question)


@app.post("/ingest")
def ingest_route():
    return {"chunks": ingest(Path(os.environ.get("CORPUS", "corpus/docs")))}


@app.get("/health")
def health():
    return {"ok": True}
