# 0004. The sample app: RAG on Azure AI Search, Postgres locally

Date: 2026-12-16. Status: accepted.

## Decision
- **Search:** one `Search` interface with two backends. Azure AI Search (hybrid keyword plus vector, managed identity) in Azure; Postgres with pgvector and full-text search locally. Both fuse keyword and vector results with Reciprocal Rank Fusion (k=60), as AI Search does for hybrid queries.
- **Chunks:** one per handbook section, with the document title. The answer must quote the number or name from the excerpt and cite `[doc]`.
- **Evaluation:** a generated handbook with made-up facts (`scripts/make_corpus.py`), so a correct answer can only come from retrieval. 34 questions, scored on retrieval hit@4 and on whether the answer contains the expected fact (`scripts/eval_rag.py`).
- **Models:** locally qwen3.5:4b and qwen3-embedding:0.6b (1,024 dimensions) behind the gateway. In Azure, the deployments `chat` and `embed` (text-embedding-3-large, 3,072 dimensions), set in Terraform.
