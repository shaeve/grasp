import { describe, it, expect } from 'vitest'
import { buildReport, chapterBand, formatPct, bandLabel } from './report.js'

const book = { book_id: 'b1', book_summary: { title: 'Deep Learning' }, chapters: [
  { number: 1, title: 'Intro' }, { number: 2, title: 'Backprop' }, { number: 3, title: 'CNNs' },
] }

describe('chapterBand', () => {
  it('bands by value for tested chapters', () => {
    expect(chapterBand(true, 90)).toBe('strong')
    expect(chapterBand(true, 50)).toBe('developing')
    expect(chapterBand(true, 10)).toBe('weak')
  })
  it('returns untested when not tested', () => {
    expect(chapterBand(false, 0)).toBe('untested')
  })
})

describe('formatPct / bandLabel', () => {
  it('formats', () => {
    expect(formatPct(72.6)).toBe('73%')
    expect(bandLabel('weak')).toBe('Needs work')
    expect(bandLabel('untested')).toBe('Not tested yet')
  })
})

describe('buildReport', () => {
  it('returns null for a null book', () => {
    expect(buildReport({ book: null, progress: {} })).toBe(null)
  })

  it('test_zero_scored_chapter_is_weak_not_untested', () => {
    const r = buildReport({ book, progress: { mastery: { 1: 0 }, xp: 0 } })
    const ch1 = r.chapters.find(c => c.number === 1)
    expect(ch1.tested).toBe(true)
    expect(ch1.band).toBe('weak')
    expect(r.coverage.chaptersTested).toBe(1)
  })

  it('computes grasp over all chapters identical to the hub', () => {
    const r = buildReport({ book, progress: { mastery: { 1: 90, 2: 60 }, xp: 100 } })
    // (90 + 60 + 0) / 3 = 50
    expect(r.bookTitle).toBe('Deep Learning')
    expect(r.grasp).toBe(50)
    expect(r.graspBand).toBe('developing')
    expect(r.level).toBe(2)
  })

  it('picks strongest and up to 3 weakest tested chapters', () => {
    const r = buildReport({ book, progress: { mastery: { 1: 90, 2: 20, 3: 40 }, xp: 0 } })
    expect(r.strongest).toEqual({ number: 1, title: 'Intro', mastery: 90 })
    expect(r.weakest.map(c => c.number)).toEqual([2, 3])
  })

  it('reports coverage for notes and flashcards of this book only', () => {
    const r = buildReport({ book, progress: { mastery: {}, xp: 0, notesGranted: ['b1'], flashcardsGranted: ['b1:1', 'b1:2', 'other:1'] } })
    expect(r.coverage.notesGenerated).toBe(true)
    expect(r.coverage.flashcardsDecks).toBe(2)
  })

  it('test_recommendations_capped_and_ordered', () => {
    const big = { book_id: 'b1', book_summary: { title: 'X' }, chapters: Array.from({ length: 8 }, (_, i) => ({ number: i + 1, title: 'C' + (i + 1) })) }
    const mastery = { 1: 5, 2: 10, 3: 15, 4: 20 }
    const r = buildReport({ book: big, progress: { mastery, xp: 0 } })
    expect(r.recommendations.length).toBe(4)
    expect(r.recommendations[0]).toContain('Chapter 1')
  })

  it('recommends taking a quiz when nothing is tested', () => {
    const r = buildReport({ book, progress: { mastery: {}, xp: 0 } })
    expect(r.recommendations[0]).toBe('Take a quiz on any chapter to start tracking your grasp.')
  })
})
