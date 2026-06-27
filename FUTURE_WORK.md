# Future Work

> Release valve for ideas that are intentionally **out of scope** for the current build of AskTheBook.
>
> Per the Scope Lock in `ARCHITECTURE.md`, no new features may be added to the roadmap after Phase 1. Anything new goes here instead.

## How to use this file

- New idea? Add it as a bullet under the right category.
- Include: **what**, **why**, **what would change**, **rough effort**.
- Do not promote anything from this file into `ARCHITECTURE.md` until the locked 9-phase plan is fully shipped.

---

## Retrieval

- **Parent-child retrieval.** Retrieve small chunks for matching, then expand to the parent section for context. Best after Phase 2 metadata (`section_path`) is in place. *Effort: ~1 day.* *Rejected because: the existing section-bounded chunks already preserve enough context for a single-book study assistant, and parent expansion would dilute precision in cross-encoder reranking.*

- **Multi-document retrieval.** Accept `book_ids: list[str]`, fan out vector + BM25 per book, merge via RRF before reranking. *Effort: ~1.5 days.* *Rejected because: product scope is single-book per session. Adding this changes the UX (book picker → tag picker, citation grouping, scope hints in the system prompt).*

- **HyDE chain refinements.** Generate K hypothetical answers, take the centroid embedding. *Effort: half a day.* *Rejected for now; revisit only if base HyDE clears its Phase 3 kill criterion.*

- **Query routing.** Classify queries as factual / conceptual / synthesis and route to different retrieval configs. *Effort: 1 day.* *Rejected because: requires a labeled query distribution we don't have.*

## Generation

- **Agentic RAG.** Let the LLM decide when to re-retrieve, call the calculator, or pull the concept graph. *Effort: 3–5 days.* *Rejected because: this is a different product (an agent, not a study assistant). Belongs in its own project.*

- **Multiple primary LLM providers (3+).** Current plan keeps Groq + one fallback. *Rejected because: provider sprawl without measurable answer-quality gain.*

- **Token-level cost dashboard.** Per-feature spend tracking surfaced in the UI. *Effort: half a day after Phase 8 traces exist.* *Rejected for now; nice-to-have if the project goes multi-user.*

## Notes & Graph

- **Interactive concept graph.** Click a node → see related chunks → launch a chat scoped to that node. *Effort: 2 days.* *Rejected because: explicit product decision — the graph is a visualization, not a navigator.*

- **Notes export to Anki / Markdown / PDF.** *Effort: half a day.* *Plausible post-1.0 feature.*

- **Spaced repetition over quiz history.** *Effort: 2 days.* *Rejected because: turns the project into an LMS.*

## Infrastructure

- **Redis for session/cache.** *Rejected because: SQLite is sufficient for single-user scope.*

- **Microservices split** (ingest, retrieve, generate as separate services). *Rejected because: monolith FastAPI is correct at this scale.*

- **Kubernetes / containerized prod deploy.** *Rejected because: Docker Compose is the right ceiling for a portfolio project.*

- **Distributed vector DB** (Qdrant cluster, Weaviate Cloud, Milvus). *Rejected because: Chroma local + sqlite is faster to develop against, easier to demo.*

- **Multiple vector DB backends behind a common interface.** *Rejected because: premature abstraction.*

- **Langfuse / LangSmith / Phoenix observability.** *Rejected because: JSONL traces under `logs/` (Phase 8) are sufficient for single-user scope. Strong interview answer: "I considered Langfuse but chose lightweight JSON tracing because this is a single-user educational application; a dedicated observability platform would add operational complexity without proportional benefit."*

- **CI eval gate** that blocks PRs on RAGAS regression. *Rejected because: flaky LLM-dependent CI is worse than honest manual runs. Phase 9 keeps CI under 2 minutes.*

- **Prompt registry / versioning system.** *Rejected because: filename + content-hash versioning (used in the cache key) is enough at this scale.*

## Evaluation

- **Pairwise LLM-as-judge** for answer quality comparisons across model swaps. *Effort: 1 day on top of Phase 8 RAGAS.* *Plausible post-1.0.*

- **Adversarial eval set** (jailbreaks, out-of-scope questions, prompt injection). *Effort: 1 day.* *Plausible post-1.0.*

- **Human eval rubric for notes and graphs.** Currently qualitative; could be structured. *Effort: half a day.* *Plausible post-1.0.*

## Frontend

- **TanStack Query for server state.** *Effort: 1 day.* *Plausible cleanup, not a feature.*

- **Feature-slice refactor** (`features/chat`, `features/notes`, etc.). *Rejected for now; current single-context structure is fine for the feature set.*

- **Mobile-responsive layout.** *Rejected because: this is a study tool, desktop-first is correct.*

---

## When to revisit this file

Only **after** all 9 phases in §7.1 of `ARCHITECTURE.md` ship and the README is written. At that point, pick at most 2 items from this list as the "v1.1 milestone." Do not let it grow into a v2 roadmap before v1 ships.
