import { describe, expect, test } from 'vitest'
import { sourceCardText } from './library.js'

describe('sourceCardText', () => {
  test('singular chapter/page + domain byline fallback', () => {
    const r = sourceCardText({
      book_summary: { title: 'X', domain: 'Physics' },
      chapters: [{}],
      page_count: 1
    })
    expect(r.title).toBe('X')
    expect(r.byline).toBe('Physics')
    expect(r.meta).toBe('1 chapter · 1 page')
  })

  test('plural + author precedence over domain', () => {
    const r = sourceCardText({
      book_summary: { title: 'Y', author: 'A', domain: 'D' },
      chapters: [{}, {}],
      page_count: 9
    })
    expect(r.byline).toBe('A')
    expect(r.meta).toBe('2 chapters · 9 pages')
  })

  test('missing fields degrade to safe defaults', () => {
    const e = sourceCardText({})
    expect(e.title).toBe('Untitled')
    expect(e.byline).toBe('')
    expect(e.meta).toBe('0 chapters · 0 pages')
  })
})
