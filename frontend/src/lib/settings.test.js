import { describe, it, expect } from 'vitest'
import { maskKey } from './settings.js'

describe('maskKey', () => {
  it('shows only the last 4 characters behind a dot leader', () => {
    expect(maskKey('sk-abcd1234')).toBe('…1234')
  })
  it('returns empty string for an empty/absent key', () => {
    expect(maskKey('')).toBe('')
    expect(maskKey(undefined)).toBe('')
  })
  it('does not expand a short key beyond its own length', () => {
    expect(maskKey('ab')).toBe('…ab')
  })
})
