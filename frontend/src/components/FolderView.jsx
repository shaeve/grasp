import { useEffect, useState } from 'react'
import {
  addFolderMember,
  folderChat,
  generateFolderNotes,
  getFolder,
  getFolderNotes,
  listBooks,
  removeFolderMember
} from '../api.js'
import { useApp } from '../context/AppContext.jsx'
import Prose from './Prose.jsx'

// A folder study surface: members + folder-wide Chat and Notes. No chapter
// rail — a folder has no unified chapter spine. Stateless chat (v1).
export default function FolderView() {
  const { state, update } = useApp()
  const folderId = state.activeFolder?.id
  const [folder, setFolder] = useState(state.activeFolder)
  const [library, setLibrary] = useState([])
  const [tab, setTab] = useState('notes')

  const refresh = async () => {
    try {
      setFolder(await getFolder(folderId))
    } catch {
      /* folder may have been deleted elsewhere */
    }
  }

  useEffect(() => {
    if (!folderId) return
    refresh()
    listBooks()
      .then((r) => setLibrary(r.books || []))
      .catch(() => setLibrary([]))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [folderId])

  if (!folderId) {
    update({ surface: 'landing' })
    return null
  }

  const memberIds = new Set((folder?.members || []).map((m) => m.book_id))
  const addable = library.filter((b) => !memberIds.has(b.book_id))

  const addSource = async (bookId) => {
    if (!bookId) return
    await addFolderMember(folderId, bookId)
    refresh()
  }
  const removeSource = async (bookId) => {
    await removeFolderMember(folderId, bookId)
    refresh()
  }

  return (
    <div className="h-screen flex flex-col bg-bg text-textp">
      <div className="border-b border-surface px-6 py-4 flex items-center gap-4">
        <button
          onClick={() => update({ surface: 'landing', activeFolder: null })}
          className="text-sm text-texts hover:text-textp"
        >
          ← library
        </button>
        <span className="text-xl">📂</span>
        <span className="font-display font-semibold text-lg">{folder?.name}</span>
        <div className="ml-auto flex gap-1">
          {['notes', 'chat'].map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`text-sm px-3 py-1.5 rounded capitalize ${
                tab === t
                  ? 'bg-accent text-white'
                  : 'bg-surface text-texts hover:text-textp'
              }`}
            >
              {t}
            </button>
          ))}
        </div>
      </div>

      {/* Member list */}
      <div className="px-6 py-3 border-b border-surface flex items-center gap-2 flex-wrap text-sm">
        <span className="text-texts">sources:</span>
        {(folder?.members || []).length === 0 && (
          <span className="text-texts/60">none yet — add one →</span>
        )}
        {(folder?.members || []).map((m) => (
          <span
            key={m.book_id}
            className="flex items-center gap-1 bg-surface rounded px-2 py-1"
          >
            {m.book_summary?.title || 'Untitled'}
            <button
              onClick={() => removeSource(m.book_id)}
              className="text-texts/50 hover:text-fail"
              aria-label="Remove source"
            >
              ×
            </button>
          </span>
        ))}
        {addable.length > 0 && (
          <select
            value=""
            onChange={(e) => addSource(e.target.value)}
            className="bg-surface/60 border border-surface rounded px-2 py-1 text-texts"
          >
            <option value="">+ add source…</option>
            {addable.map((b) => (
              <option key={b.book_id} value={b.book_id}>
                {b.book_summary?.title || b.title || 'Untitled'}
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="flex-1 min-h-0">
        {tab === 'notes' ? (
          <FolderNotes folderId={folderId} hasMembers={(folder?.members || []).length > 0} />
        ) : (
          <FolderChat folderId={folderId} folderName={folder?.name} />
        )}
      </div>
    </div>
  )
}

function FolderNotes({ folderId, hasMembers }) {
  const [notes, setNotes] = useState(null)
  const [status, setStatus] = useState('loading') // loading|none|generating|error|idle
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setStatus('loading')
    getFolderNotes(folderId)
      .then((n) => !cancelled && (setNotes(n), setStatus('idle')))
      .catch(() => !cancelled && setStatus('none'))
    return () => {
      cancelled = true
    }
  }, [folderId])

  const run = async (force = false) => {
    setStatus('generating')
    setError('')
    try {
      setNotes(await generateFolderNotes(folderId, force))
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

  if (status === 'generating')
    return (
      <Centered>
        <div className="animate-pulse">Building one study doc from every source…</div>
      </Centered>
    )
  if (status === 'loading') return <Centered><span className="text-sm">Loading notes…</span></Centered>
  if (!notes)
    return (
      <Centered>
        <div className="text-textp mb-2">Folder study notes</div>
        <div className="text-sm mb-4">
          One synthesized document drawn from every source in this folder.
        </div>
        {status === 'error' && <div className="text-fail text-sm mb-3">Error: {error}</div>}
        <button
          onClick={() => run(false)}
          disabled={!hasMembers}
          className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm font-medium disabled:opacity-30"
        >
          {hasMembers ? 'Generate folder notes' : 'Add a source first'}
        </button>
      </Centered>
    )

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center justify-between mb-4">
          <h1 className="text-2xl font-semibold text-textp">{notes.name}</h1>
          <button
            onClick={() => run(true)}
            className="text-xs px-3 py-1.5 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg"
          >
            Regenerate
          </button>
        </div>
        {notes.warnings?.length > 0 && (
          <div className="text-xs text-amber-400/80 mb-4">{notes.warnings.join(' ')}</div>
        )}
        {(notes.sources || []).map((src) => (
          <section key={src.book_id} className="mb-8">
            <h2 className="font-display font-semibold text-xl text-textp border-b border-surface pb-1 mb-3">
              {src.title}
            </h2>
            {src.hook && <p className="text-texts mb-4 leading-relaxed">{src.hook}</p>}
            {(src.sections || []).map((s, i) => (
              <div key={i} className="mb-4 text-sm leading-relaxed">
                <Prose>{s.markdown}</Prose>
              </div>
            ))}
            {src.key_terms?.length > 0 && (
              <dl className="space-y-1 text-sm mt-2">
                {src.key_terms.map((k, i) => (
                  <div key={i}>
                    <dt className="inline font-semibold text-textp">{k.term}</dt>
                    <dd className="inline text-texts">: {k.definition}</dd>
                  </div>
                ))}
              </dl>
            )}
          </section>
        ))}
      </div>
    </div>
  )
}

function FolderChat({ folderId, folderName }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)

  const send = async () => {
    const text = input.trim()
    if (!text || busy) return
    setBusy(true)
    setInput('')
    setMessages((m) => [...m, { role: 'student', content: text }])
    try {
      const r = await folderChat(folderId, text)
      setMessages((m) => [
        ...m,
        {
          role: 'professor',
          content: r.answer,
          citations: r.citations,
          citationWarning: r.citation_warning
        }
      ])
    } catch (e) {
      setMessages((m) => [...m, { role: 'professor', content: `[Error: ${e.message}]` }])
    }
    setBusy(false)
  }

  return (
    <div className="h-full flex flex-col">
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="text-texts text-sm">
            Ask across every source in{' '}
            <span className="text-textp">{folderName}</span>. Answers quote the
            source they came from.
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'student' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-2xl rounded-lg px-4 py-3 ${
                m.role === 'student'
                  ? 'bg-accent/20 text-textp'
                  : 'bg-surface text-textp border border-bg'
              }`}
            >
              <div className="text-xs text-texts mb-1 font-semibold uppercase tracking-wider">
                {m.role === 'student' ? 'You' : 'Folder'}
              </div>
              <div className="text-sm leading-relaxed">
                {m.role === 'student' ? (
                  <div className="whitespace-pre-wrap">{m.content}</div>
                ) : (
                  <Prose>{m.content}</Prose>
                )}
              </div>
              {m.citations?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {m.citations.map((c, j) => (
                    <span
                      key={j}
                      className="text-[10px] font-mono px-2 py-0.5 rounded bg-bg text-texts"
                    >
                      {c.source || c.title || (c.chapter ? `Ch.${c.chapter}` : 'source')}
                      {c.page ? ` (p.${c.page})` : ''}
                    </span>
                  ))}
                </div>
              )}
              {m.citationWarning && (
                <div className="mt-2 text-[11px] text-amber-400/90">
                  ⚠ Some quoted text couldn&rsquo;t be verified and was unquoted.
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
      <div className="border-t border-bg bg-surface p-4">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                send()
              }
            }}
            rows={2}
            placeholder="Ask across all sources..."
            className="flex-1 bg-bg border border-bg rounded-lg px-3 py-2 text-sm resize-none focus:outline-none focus:border-accent"
          />
          <button
            onClick={send}
            disabled={busy || !input.trim()}
            className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm font-medium disabled:opacity-30 disabled:cursor-not-allowed"
          >
            {busy ? '…' : 'Send'}
          </button>
        </div>
      </div>
    </div>
  )
}
