import { useEffect, useState } from 'react'
import Prose from './Prose.jsx'
import { getNotes, generateNotes } from '../api.js'
import { useApp } from '../context/AppContext.jsx'
import { grantNotesXp } from '../lib/progress.js'

export default function NotesPanel() {
  const { state, update, setState } = useApp()
  const book = state.book
  const notes =
    state.notes && book && state.notes.book_id === book.book_id ? state.notes : null
  const [status, setStatus] = useState('idle') // idle | loading | none | generating | error
  const [error, setError] = useState('')

  // On book change, try to load stored notes. A 404 means "none yet" -> show CTA.
  useEffect(() => {
    if (!book || notes) return
    let cancelled = false
    setStatus('loading')
    getNotes(book.book_id)
      .then((n) => {
        if (!cancelled) {
          update({ notes: n })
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
      const n = await generateNotes({ book_id: book.book_id, force })
      update({ notes: n })
      setState((s) => ({ ...s, progress: grantNotesXp(s.progress, book.book_id) }))
      setStatus('idle')
    } catch (e) {
      setError(e.message || 'Generation failed')
      setStatus('error')
    }
  }

  if (!book) {
    return (
      <div className="h-full flex items-center justify-center text-texts">
        <div className="text-center">
          <div className="text-2xl mb-2">📖</div>
          <div>Upload a book to generate notes</div>
        </div>
      </div>
    )
  }

  if (status === 'generating') {
    return (
      <div className="h-full flex items-center justify-center text-texts">
        <div className="text-center">
          <div className="animate-pulse">Generating study notes…</div>
          <div className="text-xs mt-2">
            Reading every chapter → synthesizing → building the glossary
          </div>
        </div>
      </div>
    )
  }

  if (status === 'loading') {
    return (
      <div className="h-full flex items-center justify-center text-texts text-sm">
        Loading notes…
      </div>
    )
  }

  if (!notes) {
    return (
      <div className="h-full flex items-center justify-center text-texts">
        <div className="text-center max-w-sm">
          <div className="text-textp mb-2">
            Study notes for {book.book_summary.title}
          </div>
          <div className="text-sm mb-4">
            A clean, comprehensive study note synthesized from the whole book,
            reworded so you can revise from it.
          </div>
          {status === 'error' && (
            <div className="text-fail text-sm mb-3">Error: {error}</div>
          )}
          <button
            onClick={() => runGenerate(false)}
            className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm font-medium"
          >
            Generate notes
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-3xl mx-auto">
        <div className="text-xs text-texts uppercase tracking-wider mb-1">
          Notes · {book.book_summary.title}
        </div>
        <h1 className="text-2xl font-semibold text-textp mb-2">{notes.title}</h1>
        {notes.hook && (
          <p className="text-texts mb-6 leading-relaxed">{notes.hook}</p>
        )}

        {notes.sections?.map((s) => (
          <section key={s.chapter} className="mb-6 text-sm leading-relaxed">
            <Prose>{s.markdown}</Prose>
          </section>
        ))}

        {notes.key_terms?.length > 0 && (
          <div className="mb-6">
            <h3 className="font-semibold text-textp mb-2">Key terms</h3>
            <dl className="space-y-1 text-sm">
              {notes.key_terms.map((k, i) => (
                <div key={i}>
                  <dt className="inline font-semibold text-textp">{k.term}</dt>
                  <dd className="inline text-texts">: {k.definition}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        <div className="text-xs text-texts border-t border-bg pt-3">
          <span aria-hidden>✦</span> synthesized from chapters{' '}
          {notes.source_chapters?.join(', ')} · reworded, not quoted
          {notes.warnings?.length > 0 && (
            <div className="text-amber-400/80 mt-1">{notes.warnings.join(' ')}</div>
          )}
        </div>

        <div className="mt-4">
          <button
            onClick={() => runGenerate(true)}
            className="text-xs px-3 py-1.5 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg transition-colors"
          >
            Regenerate
          </button>
        </div>
      </div>
    </div>
  )
}
