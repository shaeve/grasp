import { describe, it, expect } from 'vitest'
import {
  formatMs,
  formatTokens,
  formatCost,
  formatPct,
  headlineCards,
  featureRows,
} from './observability.js'

describe('formatMs', () => {
  it('uses ms below 1000 and seconds at/above', () => {
    expect(formatMs(820)).toBe('820 ms')
    expect(formatMs(1000)).toBe('1.0 s')
    expect(formatMs(1200)).toBe('1.2 s')
  })
  it('defaults missing to 0 ms', () => {
    expect(formatMs(undefined)).toBe('0 ms')
  })
})

describe('formatTokens', () => {
  it('groups thousands', () => {
    expect(formatTokens(1234)).toBe('1,234')
    expect(formatTokens(0)).toBe('0')
  })
})

describe('formatCost', () => {
  it('shows free as $0.00 and small nonzero as <$0.01', () => {
    expect(formatCost(0)).toBe('$0.00')
    expect(formatCost(0.004)).toBe('<$0.01')
    expect(formatCost(0.75)).toBe('$0.75')
  })
})

describe('formatPct', () => {
  it('renders a fraction as a whole percent', () => {
    expect(formatPct(0.5)).toBe('50%')
    expect(formatPct(0)).toBe('0%')
  })
})

describe('headlineCards', () => {
  it('builds the six cards from a full summary', () => {
    const summary = {
      total: 12,
      error_rate: 0.25,
      tokens: { total: 3456 },
      cost_usd: 0,
      cache: { hit_rate: 0.5 },
      latency_ms: { llm: { p95: 1500 } },
    }
    const cards = headlineCards(summary)
    expect(cards.map((c) => c.label)).toEqual([
      'Total calls',
      'Error rate',
      'Est. tokens',
      'Est. cost',
      'Cache hit rate',
      'LLM p95 latency',
    ])
    const byLabel = Object.fromEntries(cards.map((c) => [c.label, c.value]))
    expect(byLabel['Total calls']).toBe('12')
    expect(byLabel['Error rate']).toBe('25%')
    expect(byLabel['Est. tokens']).toBe('3,456')
    expect(byLabel['Est. cost']).toBe('$0.00')
    expect(byLabel['Cache hit rate']).toBe('50%')
    expect(byLabel['LLM p95 latency']).toBe('1.5 s')
  })
  it('does not throw on an empty summary and yields zeros', () => {
    const cards = headlineCards({})
    expect(cards).toHaveLength(6)
    expect(cards[0].value).toBe('0')
    expect(cards[1].value).toBe('0%')
  })
})

describe('featureRows', () => {
  it('sorts by count descending', () => {
    const summary = { by_feature: [{ feature: '/a', count: 2 }, { feature: '/b', count: 5 }] }
    expect(featureRows(summary).map((r) => r.feature)).toEqual(['/b', '/a'])
  })
  it('returns [] when absent', () => {
    expect(featureRows({})).toEqual([])
  })
})
