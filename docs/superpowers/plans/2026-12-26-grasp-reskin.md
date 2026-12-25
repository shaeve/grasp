# grasp Re-skin & Two-Surface Restructure — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle the app into "grasp" — a dark two-surface product (editorial RAG front door + gamified study hub) with real, client-side mastery/XP, reusing the existing panels.

**Architecture:** State-driven surface switch (`state.surface`), no router. Gamification is pure logic in `src/lib/progress.js` (vitest-tested) fed by existing quiz/notes events, persisted in localStorage. Existing panels (Chat/Notes/Quiz/Evaluation/Upload) are re-shelled, not rewritten.

**Tech Stack:** Vite + React + Tailwind; vitest (new dev-dep); Google Fonts (Press Start 2P, Space Grotesk).

**Spec:** `docs/superpowers/specs/2026-12-26-grasp-reskin-design.md`

## Global Constraints

- **Dark theme only.** No backend changes in this track. No new **runtime** deps (vitest is dev-only; fonts via Google Fonts link).
- **No chapter locking/gating** — every chapter always accessible.
- **Mastery/XP must reflect real activity** — no random/decorative numbers.
- Reuse existing panels; keep every existing feature working at every commit.
- Keep the localStorage key `book-professor-state-v1` (do not wipe the user's loaded book).
- Branch `grasp-reskin` (already created, off `phase5-generation`). Commit trailer: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.
- Fonts: Press Start 2P = arcade chrome (labels only); Space Grotesk = editorial headlines; Inter = all reading bodies.

## Review Focus

- **Mastery with zero answered questions** → mastery 0, never NaN/divide-by-zero (Task 2 tests).
- **Mastery never decreases** on a worse re-attempt — stored value is the max (Task 2 + Task 3 tests).
- **XP for notes granted once per book**, not every time the Notes tab mounts or regenerates (Task 3 tests the guard).
- **Entering the hub with no book loaded** must be impossible/no-op; **overall grasp %** with no chapters touched = 0, not NaN (Task 2 + Task 5).
- **A returning user with old localStorage** (no `progress`/`surface` keys) must load without crashing — defaults merge in (Task 3).

---

### Task 1: Theme, fonts & rename foundation

**Files:**
- Modify: `frontend/index.html` (title + font `<link>`), `frontend/tailwind.config.js` (palette + font families), `frontend/src/index.css` (font-family defaults if needed)

**Interfaces:**
- Produces: Tailwind tokens `font-pixel`, `font-display`, and colors `arcade`, `xp`, `mastery`; browser title "grasp".

- [ ] **Step 1:** Add to `index.html` `<head>`: the Google Fonts `<link>` for `Press+Start+2P` and `Space+Grotesk:wght@400;500;700`; change `<title>` to `grasp`.
- [ ] **Step 2:** Extend `tailwind.config.js` `theme.extend`: add `fontFamily.display: ['"Space Grotesk"', ...]`, `fontFamily.pixel: ['"Press Start 2P"', 'monospace']`; add colors `arcade: '#6c63ff'` (reuse accent family), `xp: '#6c63ff'`, `mastery: '#4ade80'`. (Exact hexes tunable.)
- [ ] **Step 3:** Run `npm run build`. Expected: builds clean.
- [ ] **Step 4:** Commit.

### Task 2: Gamification logic + vitest (TDD)

**Files:**
- Create: `frontend/src/lib/progress.js`, `frontend/src/lib/progress.test.js`
- Modify: `frontend/package.json` (add `vitest` devDep + `"test": "vitest run"` script), `frontend/vite.config.js` (add `test` config if needed)

**Interfaces:**
- Produces:
  - `computeChapterMastery(questions: {question_id}[], studentAnswers: Record<id,{verdict}>) -> number` (0–100).
  - `levelForXp(xp: number) -> { level, intoLevel, span, nextAt }`.
  - `awardXp(xp: number, event: 'quiz_correct'|'quiz_partial'|'notes_generated') -> number` (returns new xp).
  - `overallMastery(mastery: Record<number,number>, chapterNumbers: number[]) -> number` (0–100).

- [ ] **Step 1: Write failing tests** in `progress.test.js`:

```js
import { describe, it, expect } from 'vitest'
import { computeChapterMastery, levelForXp, awardXp, overallMastery } from './progress.js'

describe('computeChapterMastery', () => {
  it('weights correct=1, partial=0.5, else 0, over total', () => {
    const qs = [{question_id:1},{question_id:2},{question_id:3},{question_id:4}]
    const ans = {1:{verdict:'correct'},2:{verdict:'partial'},3:{verdict:'incorrect'}}
    expect(computeChapterMastery(qs, ans)).toBe(38) // (1+0.5+0+0)/4*100 = 37.5 -> round 38
  })
  it('no answers -> 0, never NaN', () => {
    expect(computeChapterMastery([{question_id:1}], {})).toBe(0)
    expect(computeChapterMastery([], {})).toBe(0)
  })
})

describe('levelForXp', () => {
  it('level 1 at 0 xp; thresholds 0/100/300/600', () => {
    expect(levelForXp(0).level).toBe(1)
    expect(levelForXp(100).level).toBe(2)
    expect(levelForXp(300).level).toBe(3)
    expect(levelForXp(50)).toMatchObject({ level: 1, nextAt: 100 })
  })
})

describe('awardXp', () => {
  it('adds per-event points', () => {
    expect(awardXp(0, 'quiz_correct')).toBe(10)
    expect(awardXp(10, 'quiz_partial')).toBe(15)
    expect(awardXp(0, 'notes_generated')).toBe(50)
  })
})

describe('overallMastery', () => {
  it('mean across chapters, untouched=0, no chapters -> 0', () => {
    expect(overallMastery({1:80,2:40}, [1,2,3])).toBe(40) // (80+40+0)/3
    expect(overallMastery({}, [])).toBe(0)
  })
})
```

- [ ] **Step 2:** Add `vitest` devDep + `"test": "vitest run"`; configure `test: { environment: 'node' }` in `vite.config.js`. Run `npm install`.
- [ ] **Step 3:** Run `npx vitest run src/lib/progress.test.js`. Expected: FAIL (module/exports missing).
- [ ] **Step 4:** Implement `progress.js` with the four pure functions. Thresholds: `levelForXp` cumulative `50*L*(L-1)` → 0,100,300,600,1000…; round all returned numbers with `Math.round`.
- [ ] **Step 5:** Run `npx vitest run src/lib/progress.test.js`. Expected: PASS.
- [ ] **Step 6:** Run `npm run build`. Expected: clean. Commit.

### Task 3: Wire progress into state & events

**Files:**
- Modify: `frontend/src/context/AppContext.jsx` (add `progress`, `surface` to `initial`), `frontend/src/components/QuizPanel.jsx` (update mastery + award XP on answer check), `frontend/src/components/NotesPanel.jsx` (award notes XP once per book)
- Create: `frontend/src/lib/progress.applied.test.js` (test the max-merge + once-guard helpers)

**Interfaces:**
- Consumes: Task 2 functions.
- Produces: `applyQuizResult(progress, quiz, studentAnswers) -> progress` and `grantNotesXp(progress, bookId, grantedBookIds) -> {progress, grantedBookIds}` helpers in `progress.js` (keeps components thin and testable).

- [ ] **Step 1: Write failing tests** `progress.applied.test.js`:

```js
import { describe, it, expect } from 'vitest'
import { applyQuizResult, grantNotesXp } from './progress.js'

it('mastery is the max of old and new; xp accrues from verdicts', () => {
  const quiz = { chapter: 1, questions: [{question_id:1},{question_id:2}] }
  const ans = { 1:{verdict:'correct'}, 2:{verdict:'correct'} }
  const p0 = { mastery:{1:90}, xp:0 }
  const p1 = applyQuizResult(p0, quiz, ans)
  expect(p1.mastery[1]).toBe(100)       // 100 > 90
  const p2 = applyQuizResult({mastery:{1:100},xp:0}, {chapter:1,questions:[{question_id:1}]}, {1:{verdict:'incorrect'}})
  expect(p2.mastery[1]).toBe(100)       // never drops below stored max
})

it('notes xp granted once per book', () => {
  const a = grantNotesXp({mastery:{},xp:0}, 'b', [])
  expect(a.progress.xp).toBe(50)
  const b = grantNotesXp(a.progress, 'b', a.grantedBookIds)
  expect(b.progress.xp).toBe(50)        // no double-grant
})
```

- [ ] **Step 2:** Run `npx vitest run src/lib/progress.applied.test.js`. Expected: FAIL.
- [ ] **Step 3:** Implement `applyQuizResult` and `grantNotesXp` in `progress.js` (grantedBookIds persisted in `progress.notesGranted: string[]`).
- [ ] **Step 4:** Run the test. Expected: PASS.
- [ ] **Step 5:** Add `progress: { mastery:{}, xp:0, notesGranted:[] }` and `surface: 'landing'` to `AppContext` `initial` (the existing `{...initial, ...saved}` spread already back-fills old localStorage — verify nested defaults survive; if not, deep-default `progress`).
- [ ] **Step 6:** In `QuizPanel.submitAnswer`, after a verdict returns, update `state.progress` via `applyQuizResult` and award XP (`quiz_correct`/`quiz_partial`). In `NotesPanel.runGenerate` success, call `grantNotesXp`.
- [ ] **Step 7:** Run `npm run build`. Expected: clean. Manually verify in-app: answering a quiz raises that chapter's mastery and XP. Commit.

### Task 4: Landing surface (editorial RAG front door)

**Files:**
- Create: `frontend/src/components/Landing.jsx`
- Modify: `frontend/src/App.jsx` (render `<Landing/>` when `state.surface === 'landing'`)

**Interfaces:**
- Consumes: UploadPanel upload flow, ChatPanel/Prose answer rendering, `state.surface`.

- [ ] **Step 1:** Build `Landing.jsx`: grasp wordmark (display font); editorial hero "Ask whatever. I'll quote the book." (Space Grotesk); upload control (reuse UploadPanel's upload logic/handler); an ask box → cited answer (reuse the RAG answer rendering with `Prose` + citation chips); a "Help me grasp →" button that calls `update({ surface: 'hub' })`, enabled only when `state.book`.
- [ ] **Step 2:** In `App.jsx`, render `<Landing/>` for `surface==='landing'`, else the hub (Task 5). Until Task 5 lands, hub can fall back to the current shell.
- [ ] **Step 3:** Run `npm run build`. Expected: clean. Manually verify: landing shows, upload works, asking returns a cited answer, "Help me grasp →" switches surface. Commit.

### Task 5: Hub shell (gamified study hub)

**Files:**
- Create: `frontend/src/components/Hub.jsx`
- Modify: `frontend/src/App.jsx` (render `<Hub/>` when `surface==='hub'`), `frontend/src/components/TabSwitcher.jsx` (arcade styling), optionally extract the chapter rail

**Interfaces:**
- Consumes: Task 2/3 progress (`levelForXp`, `overallMastery`, `state.progress`), existing panels + TabSwitcher.

- [ ] **Step 1:** Build `Hub.jsx` shell: top bar — grasp wordmark (pixel), XP bar + level (`levelForXp(progress.xp)`), overall grasp % (`overallMastery`), a "← front door" link (`update({surface:'landing'})`); left rail — chapters as "levels" with per-chapter mastery bars from `progress.mastery` (NO lock — all clickable to scope); main — existing TabSwitcher + panels (Chat/Notes/Quiz/Evaluation), framed as "missions".
- [ ] **Step 2:** Apply the arcade chrome (pixel-font labels, mastery/xp bars) per the design; keep reading bodies (panels) unchanged/legible.
- [ ] **Step 3:** Wire `App.jsx`: `surface==='hub'` → `<Hub/>`.
- [ ] **Step 4:** Run `npm run build`. Expected: clean. Manually verify end-to-end: landing → enter hub → chapter mastery bars reflect quiz results, XP/level shows, all tabs work, back to front door works. Commit.

## Final verification

- [ ] `cd frontend && npm run test` (vitest) → all green.
- [ ] `cd frontend && npm run build` → clean.
- [ ] Manual smoke in the browser: full flow (upload on landing → ask → enter hub → take a quiz → mastery + XP update → generate notes → notes XP once → back to front door), all dark, fonts applied.
