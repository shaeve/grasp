# grasp — Frontend re-skin & two-surface restructure (v1)

**Status:** design, awaiting approval. Supersedes the plain "Book Professor" single-screen UI.

## Intent & why

Turn the current single-screen app into **grasp**: a dark, two-surface study product the user approved via previews.

1. **RAG front door (landing)** — editorial-bold, quirky: *"Ask whatever. I'll quote the book."* Upload a PDF/DOCX/TXT, ask a question, get a **cited** answer. This is the production-RAG showcase.
2. **"Help me grasp" study hub** — gamified: chapters shown as **levels** (no locking), per-chapter **mastery %**, an **XP / level** indicator, holding the existing features (Chat, Notes, Quiz, Evaluation) as "missions".

Blend: **editorial** on the RAG side, **gamified/arcade** chrome on the study side; **reading surfaces stay calm and legible** (notes/chat/quiz bodies keep the clean Prose styling — pixel font is for chrome labels only). **Dark theme only.**

## Goals

- Rename **"Book Professor" → "grasp"** (wordmark, browser title, headings). Keep the localStorage key so the user's currently-loaded book isn't wiped.
- **Two surfaces** switched by app state: a `landing` RAG front door and a `hub` study area, with a "Help me grasp →" entry (enabled once a book is loaded) and a "← front door" way back.
- **Real gamification, computed client-side** from actual activity — no fake/decorative numbers, **no chapter locking**:
  - **Mastery %** per chapter, derived from quiz answer verdicts.
  - **XP** from real events (quiz correctness, generating notes), and a **level** derived from XP.
  - Persisted in localStorage; survives reloads.
- **Reuse the existing panels** (UploadPanel, ChatPanel, NotesPanel, QuizPanel, EvaluationReport, Prose) — restyle and re-shell, don't rewrite their logic.
- App stays working at every commit.

## Non-goals (separate tracks / later)

- The **multi-provider model/settings layer** (next track, after this).
- **Flashcards / Mindmap / new Report** features.
- **Backend** gamification persistence (v1 is client-side/localStorage only).
- A **routing library** (surface switching is state-based).
- Any change to RAG retrieval, notes, or quiz *logic* — this track is presentational + the gamification layer.

## Anti-goals (would make it a failure even if it "works")

- Reading surfaces made hard to read for the sake of arcade styling.
- **Locking/gating chapters** (user explicitly rejected).
- Mastery/XP that don't reflect real activity.
- Breaking Chat / Notes / Quiz / Eval during the re-skin.

## Constraints

- Dark theme only. No backend changes this track. No new **runtime** deps beyond web fonts (no router). Google Fonts: **Press Start 2P** (chrome labels) + one editorial **display** face (proposed: Space Grotesk); body stays Inter.
- Commit trailer `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. New branch off `phase5-generation` (e.g. `grasp-reskin`).

## Approaches considered

1. **State-based two-surface switch — CHOSEN.** Add `state.surface: 'landing' | 'hub'`; `App` renders `<Landing/>` or `<Hub/>`. Reuses panels, no new dep, consistent with the current state-driven tab switching.
   - *react-router* — rejected: a dependency and deep-linking machinery for two surfaces with no URL requirement yet.
   - *single screen + a mode toggle* — rejected: doesn't deliver the distinct editorial front door the user asked for.
2. **Gamification source — CHOSEN: client-side derivation from existing events**, stored in `state.progress` (localStorage).
   - *backend-persisted progress* — deferred: no backend work this track; localStorage is enough for single-user v1.
3. **Gamification math testing — CHOSEN (confirmed): pure functions in `src/lib/progress.js` + `vitest`** (dev-dep) to unit-test them TDD-style; the visual shell is verified by `npm run build` + manual. The repo has no frontend test runner today; the mastery/XP formulas are real logic worth a RED→GREEN test. **Fonts confirmed:** Press Start 2P (arcade chrome) + Space Grotesk (editorial headlines), body stays Inter.

## Decided design (the how)

### Theme / design system
- Extend `tailwind.config.js`: keep `bg`/`surface`/`accent`/`textp`/`texts`/`pass`/`warn`/`fail`; add gamified accents (`xp`, `mastery`, a brighter `arcade` accent) and `fontFamily` entries `display` (Space Grotesk) + `pixel` (Press Start 2P). Load the fonts in `index.html`.
- Two tones: **editorial** (big display type, high contrast, quirky copy) on the landing; **arcade chrome** (pixel labels, progress bars, badges) on the hub. Reading bodies keep Inter + the existing Prose component unchanged.

### Surfaces
- `state.surface` (`'landing' | 'hub'`, default `'landing'`), persisted. Entering the hub requires a loaded book.
- **`components/Landing.jsx`** (RAG front door): grasp wordmark; editorial hero ("Ask whatever. I'll quote the book."); upload (reuse UploadPanel's upload logic); an ask box → cited answer (reuse the RAG answer rendering from ChatPanel / `Prose` + citation chips); **"Help me grasp →"** button → `surface:'hub'`.
- **`components/Hub.jsx`** (study hub shell): top bar — grasp wordmark (pixel), **XP/level** indicator + overall **grasp %**, "← front door"; left rail — chapters as **levels** with per-chapter mastery bars (reuse the chapter list; **no locking**); main — the feature tabs (Chat/Notes/Quiz/Evaluation) framed as "missions" (reuse TabSwitcher + panels).

### Gamification (client-side, pure logic in `src/lib/progress.js`)
- State: `state.progress = { mastery: { [chapterNumber]: number /*0–100*/ }, xp: number }` (added to `initial`, persisted).
- `computeChapterMastery(questions, studentAnswers) -> number`: weighted score over answered questions — `correct=1, partial=0.5, incorrect/error=0` — `/ total * 100`.
- On each quiz answer check: `progress.mastery[quiz.chapter] = max(prev ?? 0, computeChapterMastery(...))` (mastery never drops).
- `awardXp(progress, event) -> progress`: `quiz_correct +10`, `quiz_partial +5`, `notes_generated +50` (guarded once per book). (Asking a question: out of scope for v1 unless trivial.)
- `levelForXp(xp) -> { level, intoLevel, span, nextAt }`: thresholds define the plan (proposed curve: level `L` starts at `50 * L * (L-1)` XP, i.e. 0/100/300/600… — tunable).
- Overall **grasp %** = mean mastery across the book's chapters (0 for untouched).
- Display: XP bar toward next level + level number (pixel), per-chapter mastery bars, overall grasp %.

### Rename
- Swap display strings "Book Professor" → "grasp" in `index.html` `<title>` and the wordmarks/headings. **Keep** the storage key `book-professor-state-v1` (bumping it would wipe the user's loaded book).

## What's left to the builder
- Exact hex values and the two accent colors (propose, tune on screen); the editorial hero copy voice; the final XP curve numbers; spacing/polish — all within this design.
- Whether to wire "ask a question" on the landing as a single-shot answer or a mini-chat (either is fine; reuse ChatPanel plumbing).
