// Pure formatting + aggregation helpers for the Insights dashboard.
// All token and cost figures are estimates; the UI labels them as such.

export function formatMs(ms) {
  const n = Number(ms) || 0
  if (n >= 1000) return (n / 1000).toFixed(1) + ' s'
  return Math.round(n) + ' ms'
}

export function formatTokens(n) {
  const v = Number(n) || 0
  return v.toLocaleString('en-US')
}

export function formatCost(usd) {
  const v = Number(usd) || 0
  if (v === 0) return '$0.00'
  if (v < 0.01) return '<$0.01'
  return '$' + v.toFixed(2)
}

export function formatPct(frac) {
  const v = Number(frac) || 0
  return Math.round(v * 100) + '%'
}

// Build the six headline stat cards defensively (missing fields read as zero).
export function headlineCards(summary) {
  const s = summary || {}
  const tokens = s.tokens || {}
  const cache = s.cache || {}
  const latency = s.latency_ms || {}
  const llm = latency.llm || {}
  return [
    { label: 'Total calls', value: String(s.total || 0) },
    { label: 'Error rate', value: formatPct(s.error_rate || 0) },
    { label: 'Est. tokens', value: formatTokens(tokens.total || 0) },
    { label: 'Est. cost', value: formatCost(s.cost_usd || 0) },
    { label: 'Cache hit rate', value: formatPct(cache.hit_rate || 0) },
    { label: 'LLM p95 latency', value: formatMs(llm.p95 || 0) },
  ]
}

// Per-feature rows, most active first (backend already sorts; re-sort defensively).
export function featureRows(summary) {
  const rows = (summary && summary.by_feature) || []
  return rows.slice().sort((a, b) => (b.count || 0) - (a.count || 0))
}
