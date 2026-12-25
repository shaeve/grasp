import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { chatStream, suggestQuestions } from '../api.js'
import { useApp } from '../context/AppContext.jsx'

// Map Markdown elements onto the app's Tailwind theme (no typography plugin), so
// the professor's answers render as clean prose instead of raw ** and - markup.
const mdComponents = {
  p: (props) => <p className="mb-2 last:mb-0" {...props} />,
  strong: (props) => <strong className="font-semibold text-textp" {...props} />,
  em: (props) => <em className="italic" {...props} />,
  ul: (props) => <ul className="list-disc ml-5 mb-2 space-y-1" {...props} />,
  ol: (props) => <ol className="list-decimal ml-5 mb-2 space-y-1" {...props} />,
  li: (props) => <li className="leading-relaxed" {...props} />,
  blockquote: (props) => (
    <blockquote
      className="border-l-2 border-accent/40 pl-3 italic text-texts my-2"
      {...props}
    />
  ),
  code: ({ inline, ...props }) =>
    inline ? (
      <code
        className="px-1 py-0.5 rounded bg-bg text-accent text-[0.85em] font-mono"
        {...props}
      />
    ) : (
      <code
        className="block p-2 rounded bg-bg text-[0.85em] font-mono overflow-x-auto my-2"
        {...props}
      />
    ),
  h1: (props) => <h3 className="font-semibold text-base mt-3 mb-1" {...props} />,
  h2: (props) => <h3 className="font-semibold text-base mt-3 mb-1" {...props} />,
  h3: (props) => <h3 className="font-semibold text-sm mt-3 mb-1" {...props} />,
  a: (props) => <a className="text-accent underline" {...props} />,
}

function Prose({ children }) {
  return (
    <div className="markdown-body">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
        {children}
      </ReactMarkdown>
    </div>
  )
}

export default function ChatPanel() {
  const { state, update, setState } = useApp()
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [suggestions, setSuggestions] = useState([])
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [state.chat.messages])

  useEffect(() => {
    if (!state.book) return
    suggestQuestions({
      book_id: state.book.book_id,
      chapter: state.activeChapter
    })
      .then((r) => setSuggestions(r.suggestions || []))
      .catch(() => setSuggestions([]))
  }, [state.book?.book_id, state.activeChapter])

  // Patch only the last (professor) message — safe because `busy` blocks
  // concurrent sends, so the streaming placeholder is always the final entry.
  const patchLast = (patch) =>
    setState((s) => {
      const messages = s.chat.messages.slice()
      const i = messages.length - 1
      if (i < 0) return s
      messages[i] =
        typeof patch === 'function' ? patch(messages[i]) : { ...messages[i], ...patch }
      return { ...s, chat: { ...s.chat, messages } }
    })

  const send = async (msgOverride) => {
    const text = (msgOverride ?? input).trim()
    if (!text || busy || !state.book) return
    setBusy(true)
    setInput('')

    // Append the user turn + an empty professor placeholder we stream into.
    setState((s) => ({
      ...s,
      chat: {
        ...s.chat,
        messages: [
          ...s.chat.messages,
          { role: 'student', content: text },
          { role: 'professor', content: '', streaming: true }
        ]
      }
    }))

    await chatStream(
      {
        book_id: state.book.book_id,
        message: text,
        session_id: state.chat.sessionId,
        chapter: state.activeChapter
      },
      {
        onToken: (tok) => patchLast((m) => ({ ...m, content: m.content + tok })),
        onFinal: (f) => {
          if (f.refused || f.answer == null) {
            patchLast((m) => ({
              ...m,
              content:
                "I couldn't find anything in this book to answer that. Try rephrasing, or ask about a topic the book covers.",
              refused: true,
              streaming: false
            }))
          } else {
            patchLast((m) => ({
              ...m,
              content: f.answer,
              citations: f.citations,
              confidence: f.confidence,
              citationWarning: f.citation_warning,
              streaming: false
            }))
          }
          if (f.session_id) {
            setState((s) => ({ ...s, chat: { ...s.chat, sessionId: f.session_id } }))
          }
        },
        onError: (e) =>
          patchLast((m) => ({
            ...m,
            content: m.content || `[Error: ${e.message}]`,
            streaming: false
          }))
      }
    )
    setBusy(false)
  }

  if (!state.book) {
    return (
      <div className="h-full flex items-center justify-center text-texts">
        <div className="text-center">
          <div className="text-2xl mb-2">📖</div>
          <div>Upload a book to begin</div>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full flex flex-col">
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {state.chat.messages.length === 0 && (
          <div className="text-texts text-sm">
            Ask anything about{' '}
            <span className="text-textp">{state.book.book_summary.title}</span>
            {state.activeChapter && (
              <> (currently scoped to Chapter {state.activeChapter})</>
            )}
          </div>
        )}

        {state.chat.messages.map((m, i) => (
          <div
            key={i}
            className={`flex ${
              m.role === 'student' ? 'justify-end' : 'justify-start'
            }`}
          >
            <div
              className={`max-w-2xl rounded-lg px-4 py-3 ${
                m.role === 'student'
                  ? 'bg-accent/20 text-textp'
                  : m.refused
                    ? 'bg-surface text-textp border border-amber-500/40'
                    : 'bg-surface text-textp border border-bg'
              }`}
            >
              <div className="text-xs text-texts mb-1 font-semibold uppercase tracking-wider">
                {m.role === 'student' ? 'You' : 'Professor'}
              </div>
              <div className="text-sm leading-relaxed">
                {m.streaming && !m.content ? (
                  <span className="text-texts italic">Professor is thinking…</span>
                ) : m.role === 'student' ? (
                  <div className="whitespace-pre-wrap">{m.content}</div>
                ) : (
                  <>
                    <Prose>{m.content}</Prose>
                    {m.streaming && (
                      <span className="inline-block w-1.5 h-4 ml-0.5 align-text-bottom bg-accent/70 animate-pulse" />
                    )}
                  </>
                )}
              </div>
              {m.citations?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {m.citations.map((c, j) => (
                    <button
                      key={j}
                      onClick={() => update({ activeChapter: c.chapter })}
                      className="text-[10px] font-mono px-2 py-0.5 rounded bg-bg text-texts hover:bg-accent/20 hover:text-textp transition-colors"
                      title={`Jump to Chapter ${c.chapter}`}
                    >
                      Ch.{c.chapter}
                      {c.title ? ` — ${c.title}` : ''}
                      {c.page ? ` (p.${c.page})` : ''}
                    </button>
                  ))}
                </div>
              )}
              {m.citationWarning && (
                <div className="mt-2 text-[11px] text-amber-400/90 flex items-start gap-1">
                  <span aria-hidden>⚠</span>
                  <span>
                    Some quoted text couldn’t be verified against the book and was
                    unquoted.
                  </span>
                </div>
              )}
            </div>
          </div>
        ))}

        <div ref={endRef} />
      </div>

      {suggestions.length > 0 && state.chat.messages.length === 0 && (
        <div className="px-6 pb-2 flex gap-2 flex-wrap">
          {suggestions.map((s, i) => (
            <button
              key={i}
              onClick={() => send(s)}
              className="text-xs px-3 py-1.5 rounded-full bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg transition-colors text-left max-w-md"
            >
              {s}
            </button>
          ))}
        </div>
      )}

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
            placeholder="Ask the Professor..."
            className="flex-1 bg-bg border border-bg rounded-lg px-3 py-2 text-sm resize-none focus:outline-none focus:border-accent"
          />
          <button
            onClick={() => send()}
            disabled={busy || !input.trim()}
            className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm font-medium disabled:opacity-30 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  )
}
