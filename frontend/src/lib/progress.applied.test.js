import { describe, it, expect } from 'vitest'
import { mergeChapterMastery, grantNotesXp } from './progress.js'

describe('mergeChapterMastery', () => {
  it('stores the max of old and new, so mastery never drops', () => {
    const p1 = mergeChapterMastery({ mastery: { 1: 90 }, xp: 0 }, 1, 100)
    expect(p1.mastery[1]).toBe(100)
    const p2 = mergeChapterMastery({ mastery: { 1: 100 }, xp: 0 }, 1, 40)
    expect(p2.mastery[1]).toBe(100) // a worse re-attempt does not lower it
  })
  it('records a new chapter', () => {
    const p = mergeChapterMastery({ mastery: {}, xp: 0 }, 3, 60)
    expect(p.mastery[3]).toBe(60)
  })
})

describe('grantNotesXp', () => {
  it('granted once per book', () => {
    const a = grantNotesXp({ mastery: {}, xp: 0, notesGranted: [] }, 'b')
    expect(a.xp).toBe(50)
    expect(a.notesGranted).toContain('b')
    const b = grantNotesXp(a, 'b')
    expect(b.xp).toBe(50) // no double-grant
  })
})
