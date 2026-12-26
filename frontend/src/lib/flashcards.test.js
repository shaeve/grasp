import { expect, test } from 'vitest'
import { advanceQueue, isDeckDone } from './flashcards.js'

test('know drops the current card', () => {
  expect(advanceQueue([0, 1, 2], 'know')).toEqual([1, 2])
})

test('again moves the current card to the back', () => {
  expect(advanceQueue([0, 1, 2], 'again')).toEqual([1, 2, 0])
})

test('isDeckDone reflects an empty queue', () => {
  expect(isDeckDone([])).toBe(true)
  expect(isDeckDone([0])).toBe(false)
})
