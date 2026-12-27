# Study Report (feature #8) Design

**Date:** 2026-12-27
**Status:** Awaiting sign-off
**Author:** shaivi (with Claude)

## Intent and why

grasp's study hub already holds Chat, Notes, Quiz, Flashcards, and Mindmap
tabs. The remaining hub feature on the roadmap is **Report**: a
student-facing study-progress report for the open source.

Right now the learner's real progress is scattered across the gamified
header (level, XP, overall grasp) and the per-chapter mastery bars on the
chapter list. There is no single place that answers "where do I stand,
what have I actually done, and what should I do next?" The Report turns
the data the app already computes into one legible, honest page: overall
grasp, level and XP, a per-chapter mastery breakdown, strongest and
weakest chapters, what has been studied, and concrete next steps.

The data is already exact (mastery comes from real quiz verdicts, XP from
real activity, with no decorative numbers), so the report invents nothing.
On top of the exact report, the learner can optionally ask for a short,
personalized "study plan" paragraph written by the LLM, grounded strictly
in those same numbers.

## Goals

- A new **Report** tab in the study hub, scoped to the currently open
  source, consistent with every other hub tab.
- A deterministic report built entirely from data the app already has
  (`state.progress` and `state.book`): overall grasp, level and XP,
  per-chapter mastery with a band label, coverage (notes generated?
  flashcards reviewed? how many chapters tested?), strongest chapter,
  weakest chapters, and rule-based recommendations.
- An optional LLM-written study-plan paragraph, generated on demand,
  grounded only in the report's own numbers and chapter titles (no
  invented facts, no book-content retrieval).
- A "Print or save as PDF" affordance so a learner can keep the report.
- Pure report-building logic unit-tested; the panel builds and smoke-tests
  like the other hub panels; the backend endpoint unit-tested.

## Non-goals

- Cross-source or cross-folder reporting. Like every hub tab, the report
  covers the one open source. A combined "all my books" report is a later
  extension.
- Historical trend lines or time series. We have current state, not a
  dated history of past states.
- Persisting the LLM study-plan paragraph. It is generated on demand and
  held in component state; closing and reopening regenerates it.
- Per-question drill-down. `studentAnswers` only reflects the quiz
  currently loaded, not a durable per-chapter answer history, so the
  report draws on persisted `progress.mastery`, not per-question detail.

## Anti-goals (would make this a failure even if it "works")

- Inventing or inflating performance claims. If the LLM paragraph asserts
  anything the numbers do not support, the feature has failed. The exact
  deterministic report is the source of truth; the paragraph only phrases
  it.
- A second, different "overall grasp" number. The report's headline grasp
  must be computed identically to the hub header, so the learner never
  sees two different grasp percentages for the same source.
- Making the report feel punitive. Low mastery on untested chapters is a
  coverage fact ("not tested yet"), not a failure, and must be framed that
  way.

## Constraints (project-wide)

- No em dashes or en dashes anywhere (UI copy, code, comments, prompts,
  this doc). ASCII hyphens only, in genuine compound words.
- Free and local first. The deterministic report makes zero network calls.
  The optional paragraph is one LLM call through the user's own configured
  provider, only when the learner asks for it.
- Frontend: Vite + React + Tailwind, dark theme, existing theme tokens
  (bg-bg, bg-surface, border-surface, text-textp, text-texts, bg-accent,
  text-mastery, text-xp, font-display). State via AppContext +
  localStorage (STORAGE_KEY 'book-professor-state-v1').
- Frontend tests: vitest, node env (no jsdom), so pure logic is
  unit-tested and components are build + smoke only.
- Backend: FastAPI flat modules, run from `backend/`. LLM calls go through
  `generation/llm.py::complete()` (the instrumented choke-point), never a
  provider SDK directly. Backend tests via pytest from `backend/`; tests
  that import `main` or `retrieval.service` trigger a torch cold start and
  must run in the background.

## Approaches considered

**A. Deterministic report only (client-only, no LLM).** A Report tab that
renders the exact report from `state.progress` + `state.book`, with
rule-based recommendations. Free, instant, offline, deterministic, nothing
invented. Weakness: the guidance is template-shaped and never
personalized in tone.

**B. LLM-generated narrative report.** Send the progress data to the LLM
and let it write the whole report as prose. Feels personal, but it costs a
call every time, can drift from the exact numbers, and the facts are
already exact, so the LLM would be re-stating known numbers with a risk of
getting them wrong.

**C. Hybrid (chosen).** The exact deterministic report from A, plus one
optional LLM study-plan paragraph generated on demand and grounded strictly
in the report's numbers and chapter titles. The numbers are always exact
and instant; the personalized tone is available on request without putting
a model call on the default path. This is the user's pick: it keeps the
honesty and zero-cost default of A while adding the personal "coach" feel,
and avoids B's risk of the model misstating facts because the paragraph is
phrasing, not fact-finding.

## How it gets built (decisions)

### Data model (grounding)

The durable, cross-chapter data is `state.progress`:
- `mastery`: map of chapter number to 0-100 (persisted, max of attempts, from quiz verdicts)
- `xp`: number
- `notesGranted`: array of book ids that have generated notes
- `flashcardsGranted`: array of "bookId:chapter" deck keys reviewed

Plus `state.book` (id, title, chapters each with number and title).

`state.studentAnswers` is NOT used by the report: it holds only the quiz
currently loaded, not a durable history.

### Deterministic layer: `frontend/src/lib/report.js` (pure)

`buildReport(state)` returns:

```
{
  bookTitle,
  grasp,            // overallMastery(progress.mastery, allChapterNumbers) - identical to hub
  graspBand,        // band(grasp)
  level, intoLevel, span, nextAt, xp,   // from levelForXp(progress.xp)
  chapters: [ { number, title, mastery, band, tested } ],   // tested = number is a key in mastery
  coverage: {
    chaptersTested, totalChapters,
    notesGenerated,            // progress.notesGranted includes book.id
    flashcardsDecks,           // count of flashcardsGranted keys starting "book.id:"
  },
  strongest,        // highest-mastery tested chapter, or null if none tested
  weakest,          // up to 3 lowest-mastery tested chapters below the "developing" floor, or []
  recommendations,  // array of strings, rule-based (below)
}
```

`band(m)`: strong if m >= 80, developing if 50 <= m < 80, weak if 1 <= m < 50, untested if not tested.

Recommendation rules (deterministic, in priority order, cap the list at ~4):
- If no chapters tested: "Take a quiz on any chapter to start tracking your grasp."
- For each weakest tested chapter below 50: "Chapter N (title) is your weakest at M%. Revise its notes, then retake the quiz."
- If untested chapters remain: "N chapters are not tested yet. Quiz them to see your real grasp."
- If notes not generated: "Generate study notes for this book to lock in the fundamentals."
- If grasp >= 80 and all chapters tested: "Strong grasp across the board. Review flashcards to keep it sharp."

`report.js` reuses `overallMastery` and `levelForXp` from `progress.js`
(no duplicated math), so the headline grasp and level match the hub
exactly.

### Optional LLM study plan

Frontend: `ReportPanel` has a "Get a personalized study plan" button. On
click it POSTs the already-computed report facts to the backend, shows a
loading state, then renders the returned paragraph with a small "estimated
by AI, grounded in your numbers" note. The paragraph is held in component
state (not persisted); a "Regenerate" action is available. Errors render
inline without breaking the deterministic report above it.

Backend: `POST /report/study-plan` with a Pydantic request carrying the
grounding facts (book title, grasp, level, xp, coverage counts, and a list
of tested chapters as {number, title, mastery}). The handler builds a
grounded prompt and returns `{ "plan": "<2 to 4 sentences>" }` via
`llm.complete(messages, max_tokens=...)`. The system prompt instructs:
use ONLY the numbers provided, invent no facts, 2 to 4 sentences,
encouraging and specific, name the weakest chapters to revise, no em or en
dashes. No retrieval and no book content, so it is one cheap call that
cannot hallucinate book facts. The endpoint is automatically captured by
feature #7's observability (the `observe("llm")` wrapper inside `complete`
plus the request-path feature binding), so no extra instrumentation is
needed.

Frontend `api.js` gains `getStudyPlan(facts)`.

### Hub wiring

- Add a `report` tab to the hub's TabSwitcher (label "Report").
- Render `ReportPanel` (new, `frontend/src/components/ReportPanel.jsx`)
  when the report tab is active, following the existing panel layout
  (max-w-3xl, dark surfaces, existing tokens).
- A "Print or save as PDF" button calls `window.print()`; minimal print
  styling so the report prints cleanly. (The eval tab is dev tooling and is
  left exactly as is.)

### Formatting

A small set of pure formatters (percent, band label to display text) live
in `report.js` alongside `buildReport`, mirroring how
`lib/observability.js` keeps formatting pure and unit-tested.

## What is left to the builder

- Exact Tailwind class choices and the visual arrangement of cards, the
  chapter table, and the study-plan block, within the existing token set
  and the max-w-3xl panel convention.
- The exact wording of the grounded system and user prompts for the
  study-plan endpoint (the doc fixes what they must and must not do, not
  their literal text).
- The `max_tokens` value for the paragraph call (small; a few hundred).
- Whether recommendations beyond the cap are dropped or the cap is tuned,
  as long as the priority order holds.

## Test plan (high level)

- `frontend/src/lib/report.test.js`: `buildReport` across states (nothing
  studied, some chapters tested, all strong, notes generated or not,
  flashcards reviewed or not); band thresholds; grasp equals
  `overallMastery` over all chapters; recommendation rules and ordering;
  formatters.
- `backend/tests/unit/test_report_endpoint.py`: `/report/study-plan`
  returns `{plan}` with `complete` monkeypatched (no real LLM), validates
  request shape, and the prompt carries the provided numbers. Imports
  `main`, so runs in the background.
- Panel: `npm run build` succeeds and the full `vitest run` suite stays
  green; manual smoke of the Report tab.
