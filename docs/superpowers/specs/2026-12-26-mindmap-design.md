# Feature #3 — Mindmap (design)

Third feature off the [grasp roadmap](2026-12-26-grasp-feature-roadmap.md). Branch `grasp-mindmap`, off `phase5-generation`. Dark theme only.

## Intent / why

The user's words: *"if a user uploads a material a mindmap is generated about how everything is connected, but only when they want to."* After reading a source, a student wants the **shape** of it — the main concepts and how they relate across the whole thing — as one picture, generated on demand.

## Goals

- A **whole-source** concept map (not per-chapter — the point is cross-chapter connections), generated **on demand** from a Generate button.
- Nodes = key concepts (each tagged with the chapter it comes from); edges = relationships between them, each with a short label.
- Rendered as a legible dark-theme graph in a Hub **Mindmap** tab; concepts colored by chapter so the clusters read at a glance.
- Persisted like Notes (generate once, reopen instantly; Regenerate to redo).
- Deleting a source removes its mindmap.

## Non-goals / anti-goals

- Manual editing / dragging / adding nodes (v1 is read-only).
- Per-chapter mini-maps.
- A physics force-simulation or a heavy graph library — layout is deterministic and dependency-light (see Approaches).
- Mindmap changing XP or mastery (it's a view; no gamification hooks in v1).
- Huge graphs — capped at a readable size (≈6 concepts/chapter, hard cap ≈24 nodes).

## Approaches considered

**Generation**

1. **Map-reduce over chapters** *(chosen)* — MAP: per chapter, extract ~4 key concepts (label). REDUCE: one call given all concepts (with their chapters) returns the edges (relationships) between them. Robust on the free tier (small calls), and every node is chapter-tagged for coloring. Mirrors the NotesEngine shape.
2. One call over the whole book. Rejected — overflows context on big sources and drops topics.
3. Derive from existing Notes `key_terms`/`sections`. Rejected — couples Mindmap to Notes existing first; concepts straight from chapters are more complete.

**Visualization**

1. **Hand-rolled SVG, deterministic layout** *(chosen)* — concepts grouped by chapter into clusters arranged around a ring; edges drawn as curved SVG paths; nodes are labeled pills colored by chapter. No new dependency, fully theal-able, and the layout is a **pure function** (`layoutGraph(nodes, edges) -> positioned`) we can unit-test. Hover highlights a node's edges; clicking a node scopes chat to its chapter.
2. A graph library (reactflow / vis-network / d3-force). Rejected for v1 — adds weight and a physics sim we don't need; a clustered ring is clear and stable. (Revisit if we later want drag/zoom/physics.)

## How it works

### Backend

- **`mindmap_engine.py`**:
  - `extract_concepts(book_title, chapter, chapter_title, chunks, k=4) -> list[{id, label, chapter}]` — one `complete()` call per chapter; `id` is a slug of `label`.
  - `connect(book_title, concepts) -> list[{source, target, label}]` — one `complete()` call over all concept labels; keeps only edges whose endpoints are known concept ids.
  - `generate(book, get_chapter_chunks) -> {nodes, edges, source_chapters, warnings}` — map then reduce; degrades to `{nodes, edges: []}` if the connect step fails (still a usable, if unlinked, map), and to an empty graph if extraction yields nothing. Never raises.
- **Storage** — new `mindmap` table keyed by `book_id` (like notes). `get_mindmap(book_id)`, `put_mindmap(book_id, graph)`, `delete_mindmap_for_book(book_id)`.
- **Endpoints** — `POST /mindmap/generate` `{book_id, force?}` (404 if no book; cached unless `force`); `GET /mindmap/{book_id}` (graph or 404). `DELETE /book/{id}` also clears the mindmap.

### Frontend

- **`api.js`** — `generateMindmap({book_id, force?})`, `getMindmap(book_id)`.
- **`src/lib/mindmap.js`** — `layoutGraph(nodes, edges, {width, height})` → `{ positioned: [{...node, x, y}], links: [{...edge, x1,y1,x2,y2}] }`, deterministic (chapters as clusters on a ring, concepts spread within each cluster). Pure, unit-tested.
- **`MindmapPanel.jsx`** — reads `state.mindmap`; a Generate control when absent; while generating, a loading state; with a graph, an SVG from `layoutGraph` (nodes colored by chapter, curved edges, a chapter legend), hover-to-highlight, click-a-node to scope chat to its chapter; a Regenerate control.
- **`Hub.jsx`** — render the panel; **`TabSwitcher`** gains a `Mindmap` tab. **`AppContext`** `initial` gains `mindmap: null`.

### Text mockup — the Mindmap tab

```
  Mindmap · Field Manual of the Veltrine Mariners' Guild        [Regenerate]
  legend:  ● Ch.1  ● Ch.2  ● Ch.3  ● Ch.4 ...

                     ( saltglass hull )───forged from──( sea-glass )
                          │                                 │
                     navigates-by                      traded-at
                          │                                 │
                   ( three moons )──guides──( tide tables )─( ports )
```

## Review focus (for the plan)

1. **Connect-step failure still yields a map** — if the edges call fails or returns junk, `generate` returns the nodes with `edges: []`, not a 500.
2. **Edges reference real nodes only** — an edge whose `source`/`target` isn't a known concept id is dropped (no dangling links in the SVG).
3. **Empty/thin source** — a source that yields no concepts returns an empty graph and the panel shows a "not enough to map" state, not an error.
4. **Delete cleans the mindmap** — after deleting a source, its mindmap row is gone and `GET /mindmap/{id}` 404s.
5. **Layout is total** — `layoutGraph` places every node (including a single node, or nodes with no edges) within the viewport; no NaN coordinates.
6. **Stale localStorage** — a returning user with no `mindmap` key opens the tab without a crash.

## Out of scope, noted

Drag/zoom/pan, manual editing, export to image, and per-chapter maps — later, not now.
