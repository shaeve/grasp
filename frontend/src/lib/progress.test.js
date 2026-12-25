import { describe, it, expect } from 'vitest'
import {
  computeChapterMastery,
  levelForXp,
  awardXp,
  overallMastery
} from './progress.js'

describe('computeChapterMastery', () => {
  it('weights correct=1, partial=0.5, else 0, over total', () => {
    const qs = [
      { question_id: 1 },
      { question_id: 2 },
      { question_id: 3 },
      { question_id: 4 }
    ]
    const ans = {
      1: { verdict: 'correct' },
      2: { verdict: 'partial' },
      3: { verdict: 'incorrect' }
    }
    expect(computeChapterMastery(qs, ans)).toBe(38) // (1+0.5+0+0)/4*100 = 37.5 -> 38
  })
  it('no answers -> 0, never NaN', () => {
    expect(computeChapterMastery([{ question_id: 1 }], {})).toBe(0)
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
    expect(overallMastery({ 1: 80, 2: 40 }, [1, 2, 3])).toBe(40) // (80+40+0)/3
    expect(overallMastery({}, [])).toBe(0)
  })
})
