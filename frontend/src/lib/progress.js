// Pure gamification logic for grasp's study hub.
// Mastery and XP are derived from REAL activity (quiz verdicts, notes generated)
// — no decorative numbers — and every returned number is rounded.

const VERDICT_WEIGHT = { correct: 1, partial: 0.5, incorrect: 0, error: 0 }
const XP_EVENT = {
  quiz_correct: 10,
  quiz_partial: 5,
  notes_generated: 50,
  flashcards_reviewed: 15
}

// XP at which a given level starts: level L begins at 50*L*(L-1) -> 0,100,300,600,1000...
const levelStartXp = (level) => 50 * level * (level - 1)

export function computeChapterMastery(questions, studentAnswers = {}) {
  const total = questions?.length || 0
  if (!total) return 0
  let score = 0
  for (const q of questions) {
    const verdict = studentAnswers?.[q.question_id]?.verdict
    score += VERDICT_WEIGHT[verdict] ?? 0
  }
  return Math.round((score / total) * 100)
}

export function levelForXp(xp = 0) {
  let level = 1
  while (levelStartXp(level + 1) <= xp) level += 1
  const start = levelStartXp(level)
  const nextAt = levelStartXp(level + 1)
  return {
    level,
    intoLevel: Math.round(xp - start),
    span: Math.round(nextAt - start),
    nextAt: Math.round(nextAt)
  }
}

export function awardXp(xp = 0, event) {
  return Math.round(xp + (XP_EVENT[event] ?? 0))
}

export function overallMastery(mastery = {}, chapterNumbers = []) {
  if (!chapterNumbers.length) return 0
  const sum = chapterNumbers.reduce((acc, ch) => acc + (mastery[ch] || 0), 0)
  return Math.round(sum / chapterNumbers.length)
}

// Store a chapter's mastery as the max of old and new, so a worse re-attempt
// never lowers it. Returns a new progress object.
export function mergeChapterMastery(progress, chapter, masteryValue) {
  const prev = progress.mastery?.[chapter] ?? 0
  return {
    ...progress,
    mastery: {
      ...progress.mastery,
      [chapter]: Math.max(prev, Math.round(masteryValue))
    }
  }
}

// Award the one-time notes XP for a book, guarded so it is granted once.
export function grantNotesXp(progress, bookId) {
  const granted = progress.notesGranted || []
  if (granted.includes(bookId)) return progress
  return {
    ...progress,
    xp: awardXp(progress.xp, 'notes_generated'),
    notesGranted: [...granted, bookId]
  }
}

// Award the one-time flashcards XP for a (book, chapter) deck, granted once.
// Only touches xp + flashcardsGranted — mastery stays quiz-driven.
export function grantFlashcardsXp(progress, bookId, chapter) {
  const key = `${bookId}:${chapter}`
  const granted = progress.flashcardsGranted || []
  if (granted.includes(key)) return progress
  return {
    ...progress,
    xp: awardXp(progress.xp, 'flashcards_reviewed'),
    flashcardsGranted: [...granted, key]
  }
}
