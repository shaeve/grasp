import { useEffect, useState } from 'react'
import { generateMindmap, getMindmap } from '../api.js'
import { useApp } from '../context/AppContext.jsx'
import { layoutGraph } from '../lib/mindmap.js'

const W = 800
const H = 600
const PALETTE = [
  '#8b7bff', '#4ade80', '#f59e0b', '#38bdf8',
  '#f472b6', '#a3e635', '#fb7185', '#22d3ee'
]

// On-demand whole-source concept map. Read-only SVG, no XP/mastery hooks.
export default function MindmapPanel() {
  const { state, update } = useApp()
  const book = state.book
  const graph =
    state.mindmap && book && state.mindmap.book_id === book.book_id
      ? state.mindmap
      : null
  const [status, setStatus] = useState('idle') // idle|loading|none|generating|error
  const [error, setError] = useState('')
  const [hovered, setHovered] = useState(null)

  useEffect(() => {
    if (!book || graph) return
    let cancelled = false
    setStatus('loading')
    getMindmap(book.book_id)
      .then((g) => {
        if (!cancelled) {
          update({ mindmap: { ...g, book_id: book.book_id } })
          setStatus('idle')
        }
      })
      .catch(() => {
        if (!cancelled) setStatus('none')
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book?.book_id])

  const runGenerate = async (force = false) => {
    setStatus('generating')
    setError('')
    try {
      const g = await generateMindmap({ book_id: book.book_id, force })
      update({ mindmap: { ...g, book_id: book.book_id } })
      setStatus('idle')
    } catch (e) {
      setError(e.message || 'Generation failed')
      setStatus('error')
    }
  }

  const Centered = ({ children }) => (
    <div className="h-full flex items-center justify-center text-texts">
      <div className="text-center max-w-sm px-6">{children}</div>
    </div>
  )

  if (!book) return <Centered>Upload a source to map it.</Centered>

  if (status === 'generating') {
    return <Centered><div className="animate-pulse">Mapping the concepts…</div></Centered>
  }
  if (status === 'loading') {
    return <Centered><span className="text-sm">Loading mindmap…</span></Centered>
  }
  if (!graph) {
    return (
      <Centered>
        <div className="text-textp mb-2">Concept map for {book.book_summary.title}</div>
        <div className="text-sm mb-4">
          A single picture of the key concepts and how they connect across the
          whole source.
        </div>
        {status === 'error' && (
          <div className="text-fail text-sm mb-3">Error: {error}</div>
        )}
        <button
          onClick={() => runGenerate(false)}
          className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm font-medium"
        >
          Generate mindmap
        </button>
      </Centered>
    )
  }

  const nodes = graph.nodes || []
  if (nodes.length === 0) {
    return (
      <Centered>
        <div className="text-textp mb-2">Not enough to map here.</div>
        <div className="text-sm mb-4">
          This source didn&rsquo;t yield enough concepts to draw a map.
        </div>
        <button
          onClick={() => runGenerate(true)}
          className="text-xs px-3 py-1.5 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg"
        >
          Try again
        </button>
      </Centered>
    )
  }

  const chapters = graph.source_chapters?.length
    ? graph.source_chapters
    : [...new Set(nodes.map((n) => n.chapter))]
  const colorFor = (ch) => PALETTE[Math.max(0, chapters.indexOf(ch)) % PALETTE.length]
  const { positioned, links } = layoutGraph(nodes, graph.edges || [], { width: W, height: H })
  const dim = (id) => hovered && hovered !== id

  return (
    <div className="h-full flex flex-col p-4">
      <div className="flex items-center justify-between mb-2 flex-wrap gap-2">
        <div className="text-sm text-texts truncate">
          Mindmap · {book.book_summary.title}
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 flex-wrap">
            {chapters.map((ch) => (
              <span key={ch} className="flex items-center gap-1 text-xs text-texts">
                <span
                  className="inline-block w-2.5 h-2.5 rounded-full"
                  style={{ background: colorFor(ch) }}
                />
                Ch.{ch}
              </span>
            ))}
          </div>
          <button
            onClick={() => runGenerate(true)}
            className="text-xs px-3 py-1.5 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg"
          >
            Regenerate
          </button>
        </div>
      </div>

      {graph.warnings?.length > 0 && (
        <div className="text-xs text-amber-400/80 mb-1">{graph.warnings.join(' ')}</div>
      )}

      <div className="flex-1 min-h-0 bg-surface/40 rounded-xl border border-bg overflow-hidden">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-full" preserveAspectRatio="xMidYMid meet">
          {links.map((l, i) => {
            const faded = hovered && hovered !== l.source && hovered !== l.target
            return (
              <g key={i} opacity={faded ? 0.12 : 0.65}>
                <line
                  x1={l.x1} y1={l.y1} x2={l.x2} y2={l.y2}
                  stroke="#8b94a7" strokeWidth={1.2}
                />
                {l.label && (
                  <text
                    x={(l.x1 + l.x2) / 2} y={(l.y1 + l.y2) / 2}
                    fill="#8b94a7" fontSize="10" textAnchor="middle"
                  >
                    {l.label}
                  </text>
                )}
              </g>
            )
          })}
          {positioned.map((n) => (
            <g
              key={n.id}
              opacity={dim(n.id) ? 0.3 : 1}
              onMouseEnter={() => setHovered(n.id)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => update({ activeChapter: n.chapter })}
              style={{ cursor: 'pointer' }}
            >
              <circle cx={n.x} cy={n.y} r={9} fill={colorFor(n.chapter)} />
              <text
                x={n.x} y={n.y - 14}
                fill="#e6e8ee" fontSize="12" textAnchor="middle"
              >
                {n.label.length > 22 ? n.label.slice(0, 21) + '…' : n.label}
              </text>
            </g>
          ))}
        </svg>
      </div>
    </div>
  )
}
