import { useEffect, useRef, useState } from 'react'
import {
  createFolder,
  deleteBook,
  deleteFolder,
  listBooks,
  listFolders,
  uploadBook
} from '../api.js'
import { useApp } from '../context/AppContext.jsx'
import ChatPanel from './ChatPanel.jsx'
import FolderCard from './FolderCard.jsx'
import Library from './Library.jsx'
import SettingsModal from './SettingsModal.jsx'
import InsightsModal from './InsightsModal.jsx'

// The RAG front door: editorial, quirky — "ask whatever, I'll quote the source."
// Upload a document, ask a question, get a cited answer. A Library of every
// uploaded source sits below; a "Help me grasp" button (enabled once a book is
// loaded) crosses into the gamified study hub.
export default function Landing() {
  const { state, update } = useApp()
  const fileInput = useRef(null)
  const [upStatus, setUpStatus] = useState('')
  const [upErr, setUpErr] = useState('')
  const [library, setLibrary] = useState([])
  const [folders, setFolders] = useState([])
  const [newFolder, setNewFolder] = useState('')
  const [showSettings, setShowSettings] = useState(false)
  const [showInsights, setShowInsights] = useState(false)

  const refresh = async () => {
    try {
      const { books } = await listBooks()
      setLibrary(books || [])
    } catch {
      // Backend may be unreachable; the shelf just stays empty.
    }
  }

  const refreshFolders = async () => {
    try {
      setFolders((await listFolders()) || [])
    } catch {
      // Backend may be unreachable; the folders row just stays empty.
    }
  }

  useEffect(() => {
    refresh()
    refreshFolders()
  }, [])

  const addFolder = async () => {
    const name = newFolder.trim()
    if (!name) return
    try {
      await createFolder(name)
      setNewFolder('')
      await refreshFolders()
    } catch (e) {
      setUpErr(e.message)
    }
  }

  const openFolder = (folder) => update({ surface: 'folder', activeFolder: folder })

  const removeFolder = async (id) => {
    try {
      await deleteFolder(id)
      await refreshFolders()
    } catch (e) {
      setUpErr(e.message)
    }
  }

  const openBook = (book) => {
    update({
      book,
      activeChapter: null,
      chat: { messages: [], sessionId: null },
      quiz: null,
      notes: null,
      studentAnswers: {}
    })
  }

  const removeBook = async (id) => {
    try {
      await deleteBook(id)
      await refresh()
      if (id === state.book?.book_id) {
        update({ book: null, chat: { messages: [], sessionId: null } })
      }
    } catch (e) {
      setUpErr(e.message)
    }
  }

  const handleFile = async (file) => {
    if (!file) return
    setUpErr('')
    setUpStatus('Uploading…')
    try {
      const result = await uploadBook(file, (p) =>
        setUpStatus(p < 100 ? `Uploading… ${p}%` : 'Parsing → chunking → embedding…')
      )
      openBook(result)
      await refresh()
      setUpStatus('')
    } catch (e) {
      setUpErr(e.message)
      setUpStatus('')
    }
  }

  return (
    <div className="h-screen overflow-y-auto bg-bg text-textp">
      <div className="max-w-3xl mx-auto px-6 py-10">
        <div className="flex items-center justify-between mb-14">
          <div className="font-display text-2xl font-bold tracking-tight lowercase">
            grasp
          </div>
          <div className="flex items-center gap-3">
            {state.book && (
              <button
                onClick={() => update({ surface: 'hub' })}
                className="font-pixel text-[10px] px-3 py-2 rounded bg-accent text-white hover:bg-accent/90 transition-colors"
              >
                HELP ME GRASP →
              </button>
            )}
            <button
              onClick={() => setShowInsights(true)}
              title="Insights"
              aria-label="Insights"
              className="text-texts hover:text-textp text-xl leading-none px-2 py-1"
            >
              📊
            </button>
            <button
              onClick={() => setShowSettings(true)}
              title="Model settings"
              aria-label="Model settings"
              className="text-texts hover:text-textp text-xl leading-none px-2 py-1"
            >
              ⚙
            </button>
          </div>
        </div>
        {showSettings && <SettingsModal onClose={() => setShowSettings(false)} />}
        {showInsights && <InsightsModal onClose={() => setShowInsights(false)} />}

        <h1 className="font-display font-bold leading-[1.05] tracking-tight text-5xl sm:text-6xl mb-5">
          Ask whatever.
          <br />
          I&rsquo;ll quote the source.
        </h1>
        <p className="font-display text-lg text-texts max-w-xl mb-10">
          Drop a PDF, Word, PowerPoint, or text file. Ask a question. Get the
          answer, with the exact line it came from, or an honest &ldquo;not in
          here.&rdquo;
        </p>

        <div className="mb-8">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-pixel text-[10px] text-texts tracking-wider">
              YOUR FOLDERS
            </h2>
            <div className="flex items-center gap-2">
              <input
                value={newFolder}
                onChange={(e) => setNewFolder(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && addFolder()}
                placeholder="New folder…"
                className="bg-surface/60 border border-surface rounded px-2 py-1 text-sm text-textp placeholder:text-texts/50 focus:border-accent outline-none w-36"
              />
              <button
                onClick={addFolder}
                className="text-xs px-3 py-1.5 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-surface"
              >
                + Create
              </button>
            </div>
          </div>
          {folders.length === 0 ? (
            <p className="text-sm text-texts/70">
              Group several sources on one subject, then study and make notes
              across all of them together.
            </p>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {folders.map((f) => (
                <FolderCard
                  key={f.id}
                  folder={f}
                  onOpen={openFolder}
                  onDelete={removeFolder}
                />
              ))}
            </div>
          )}
        </div>

        <Library
          books={library}
          activeId={state.book?.book_id}
          onOpen={openBook}
          onDelete={removeBook}
        />

        {!state.book ? (
          <div>
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                handleFile(e.dataTransfer.files?.[0])
              }}
              onClick={() => fileInput.current?.click()}
              className="border-2 border-dashed border-texts/30 hover:border-accent rounded-xl p-12 text-center cursor-pointer transition-colors"
            >
              <input
                ref={fileInput}
                type="file"
                accept=".pdf,.docx,.pptx,.txt"
                className="hidden"
                onChange={(e) => handleFile(e.target.files?.[0])}
              />
              <div className="font-display text-xl text-textp mb-1">
                Drop a document to begin
              </div>
              <div className="text-sm text-texts">or click to browse</div>
            </div>
            {upStatus && <div className="mt-3 text-sm text-texts">{upStatus}</div>}
            {upErr && <div className="mt-3 text-sm text-fail">{upErr}</div>}
          </div>
        ) : (
          <div>
            <div className="flex items-center gap-3 mb-4">
              <span className="text-sm text-texts">Reading</span>
              <span className="font-display font-semibold text-textp">
                {state.book.book_summary?.title}
              </span>
              <button
                onClick={() => update({ book: null, chat: { messages: [], sessionId: null } })}
                className="text-xs text-texts hover:text-textp underline"
              >
                change
              </button>
            </div>
            <div className="h-[460px] border border-surface rounded-xl overflow-hidden bg-bg">
              <ChatPanel />
            </div>
            <div className="mt-6 flex items-center gap-3">
              <button
                onClick={() => update({ surface: 'hub' })}
                className="font-pixel text-[11px] px-4 py-3 rounded bg-accent text-white hover:bg-accent/90 transition-colors"
              >
                HELP ME GRASP →
              </button>
              <span className="text-sm text-texts">
                notes, quizzes, mastery, all in the study hub.
              </span>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
