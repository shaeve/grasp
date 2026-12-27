import { useEffect, useState } from 'react'
import { getObservabilitySummary, getObservabilityEvents } from '../api.js'
import { headlineCards, featureRows, formatMs } from '../lib/observability.js'

// Dark dashboard showing recorded LLM + retrieval telemetry. Read-only: it
// fetches the summary and recent events on mount. All token and cost figures
// are estimates (the backend labels them so).
export default function InsightsModal({ onClose }) {
  const [summary, setSummary] = useState(null)
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([getObservabilitySummary(), getObservabilityEvents(50)])
      .then(([s, e]) => {
        setSummary(s)
        setEvents(e.events || [])
      })
      .catch((err) => setError(err.message || 'Could not load insights.'))
      .finally(() => setLoading(false))
  }, [])

  const cards = headlineCards(summary || {})
  const features = featureRows(summary || {})

  const shortTime = (ts) => {
    if (!ts) return ''
    const t = String(ts)
    const i = t.indexOf('T')
    return i >= 0 ? t.slice(i + 1, i + 9) : t
  }

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-bg border border-surface rounded-lg w-full max-w-3xl p-6 text-textp max-h-[85vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between mb-5">
          <div>
            <h2 className="font-display font-semibold text-xl">Insights</h2>
            <p className="text-xs text-texts mt-1">
              LLM and retrieval activity. Token and cost figures are estimates.
            </p>
          </div>
          <button
            onClick={onClose}
            className="text-texts hover:text-textp text-xl leading-none"
          >
            ×
          </button>
        </div>

        {loading && <div className="text-sm text-texts">Loading…</div>}
        {error && <div className="text-sm text-red-400">{error}</div>}

        {!loading && !error && (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-6">
              {cards.map((c) => (
                <div
                  key={c.label}
                  className="bg-surface/60 border border-surface rounded p-3"
                >
                  <div className="text-xs text-texts">{c.label}</div>
                  <div className="font-display text-lg font-semibold mt-1">{c.value}</div>
                </div>
              ))}
            </div>

            <h3 className="font-display font-semibold text-sm mb-2">By feature</h3>
            {features.length === 0 ? (
              <div className="text-sm text-texts mb-6">No calls recorded yet.</div>
            ) : (
              <table className="w-full text-sm mb-6">
                <thead>
                  <tr className="text-texts text-left border-b border-surface">
                    <th className="py-1 font-normal">Feature</th>
                    <th className="py-1 font-normal text-right">Calls</th>
                    <th className="py-1 font-normal text-right">Errors</th>
                    <th className="py-1 font-normal text-right">p50</th>
                    <th className="py-1 font-normal text-right">p95</th>
                  </tr>
                </thead>
                <tbody>
                  {features.map((f) => (
                    <tr key={f.feature} className="border-b border-surface/40">
                      <td className="py-1 font-mono text-xs">{f.feature}</td>
                      <td className="py-1 text-right">{f.count}</td>
                      <td className="py-1 text-right">{f.errors}</td>
                      <td className="py-1 text-right">{formatMs(f.p50_ms)}</td>
                      <td className="py-1 text-right">{formatMs(f.p95_ms)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            <h3 className="font-display font-semibold text-sm mb-2">Recent activity</h3>
            {events.length === 0 ? (
              <div className="text-sm text-texts">Nothing yet. Ask a question to see calls here.</div>
            ) : (
              <ul className="text-xs space-y-1">
                {events.map((e, i) => (
                  <li
                    key={i}
                    className="flex items-center justify-between bg-surface/40 rounded px-2 py-1"
                  >
                    <span className="text-texts font-mono">{shortTime(e.ts)}</span>
                    <span className="flex-1 px-2 truncate">
                      {e.feature} · {e.kind}
                      {e.model ? ' · ' + e.model : ''}
                    </span>
                    <span className="text-texts">{formatMs(e.latency_ms)}</span>
                    <span
                      className={
                        'ml-2 ' + (e.status === 'error' ? 'text-red-400' : 'text-green-400')
                      }
                    >
                      {e.status === 'error' ? '✗' : '✓'}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </div>
  )
}
