// Deterministic study-report builder for grasp's study hub.
// Turns the durable progress state (lib/progress.js data) plus the open
// book into a report object. Pure and side-effect free: no network calls,
// no decorative numbers. The headline grasp reuses overallMastery so it is
// identical to the hub header; level reuses levelForXp.

import { overallMastery, levelForXp } from './progress.js'

const BAND_LABEL = {
  strong: 'Strong',
  developing: 'Developing',
  weak: 'Needs work',
  untested: 'Not tested yet',
}

export function chapterBand(tested, mastery) {
  if (!tested) return 'untested'
  if (mastery >= 80) return 'strong'
  if (mastery >= 50) return 'developing'
  return 'weak'
}

export function formatPct(n) {
  return `${Math.round(n || 0)}%`
}

export function bandLabel(band) {
  return BAND_LABEL[band] || ''
}

export function buildReport(state) {
  const book = state?.book
  if (!book || !Array.isArray(book.chapters) || book.chapters.length === 0) {
    return null
  }

  const bookId = book.book_id
  const bookTitle = book.book_summary?.title || book.title || ''

  const progress = state.progress || {}
  const mastery = progress.mastery || {}
  const xp = progress.xp || 0
  const tested = (n) => Object.prototype.hasOwnProperty.call(mastery, n)

  const chapters = book.chapters.map((c) => {
    const m = mastery[c.number] || 0
    const isTested = tested(c.number)
    return {
      number: c.number,
      title: c.title,
      mastery: m,
      tested: isTested,
      band: chapterBand(isTested, m),
    }
  })

  const totalChapters = chapters.length
  const testedChapters = chapters.filter((c) => c.tested)
  const chaptersTested = testedChapters.length

  const grasp = overallMastery(mastery, chapters.map((c) => c.number))
  const graspBand = chaptersTested === 0 ? 'untested' : chapterBand(true, grasp)
  const { level, intoLevel, span, nextAt } = levelForXp(xp)

  const notesGenerated = (progress.notesGranted || []).includes(bookId)
  const flashcardsDecks = (progress.flashcardsGranted || []).filter((k) =>
    k.startsWith(bookId + ':')
  ).length

  // Ties resolve to the lowest chapter number (chapters are iterated in order).
  let strongest = null
  for (const c of testedChapters) {
    if (strongest === null || c.mastery > strongest.mastery) {
      strongest = { number: c.number, title: c.title, mastery: c.mastery }
    }
  }

  const weakest = testedChapters
    .filter((c) => c.mastery < 50)
    .slice()
    .sort((a, b) => a.mastery - b.mastery || a.number - b.number)
    .slice(0, 3)
    .map((c) => ({ number: c.number, title: c.title, mastery: c.mastery }))

  const untested = totalChapters - chaptersTested
  const recommendations = []
  if (chaptersTested === 0) {
    recommendations.push('Take a quiz on any chapter to start tracking your grasp.')
  }
  for (const c of weakest) {
    recommendations.push(
      `Chapter ${c.number} (${c.title}) is your weakest at ${c.mastery}%. Revise its notes, then retake the quiz.`
    )
  }
  if (untested > 0) {
    recommendations.push(
      untested === 1
        ? '1 chapter is not tested yet. Quiz it to see your real grasp.'
        : `${untested} chapters are not tested yet. Quiz them to see your real grasp.`
    )
  }
  if (!notesGenerated) {
    recommendations.push('Generate study notes for this book to lock in the fundamentals.')
  }
  if (grasp >= 80 && chaptersTested === totalChapters) {
    recommendations.push('Strong grasp across the board. Review flashcards to keep it sharp.')
  }

  return {
    bookTitle,
    grasp,
    graspBand,
    level,
    intoLevel,
    span,
    nextAt,
    xp,
    chapters,
    coverage: { chaptersTested, totalChapters, notesGenerated, flashcardsDecks },
    strongest,
    weakest,
    recommendations: recommendations.slice(0, 4),
  }
}
