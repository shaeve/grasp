import { useApp } from '../context/AppContext.jsx'
import { generateQuiz, generateFlashcards } from '../api.js'
import { levelForXp, overallMastery } from '../lib/progress.js'
import TabSwitcher from './TabSwitcher.jsx'
import ChatPanel from './ChatPanel.jsx'
import NotesPanel from './NotesPanel.jsx'
import QuizPanel from './QuizPanel.jsx'
import FlashcardsPanel from './FlashcardsPanel.jsx'
import MindmapPanel from './MindmapPanel.jsx'
import ReportPanel from './ReportPanel.jsx'
import EvaluationReport from './EvaluationReport.jsx'

// The gamified study hub: real mastery/XP (from quiz + notes activity) shown in
// arcade chrome. Chapters are "levels" with mastery bars but are NEVER locked —
// every chapter is always clickable.
export default function Hub() {
  const { state, update } = useApp()
  const book = state.book
  const chapters = book?.chapters || []
  const mastery = state.progress?.mastery || {}
  const xp = state.progress?.xp || 0
  const lvl = levelForXp(xp)
  const grasp = overallMastery(
    mastery,
    chapters.map((c) => c.number)
  )
  const xpPct = lvl.span ? Math.min(100, (lvl.intoLevel / lvl.span) * 100) : 100

  const runQuiz = async (n) => {
    update({ activeTab: 'quiz', quiz: { status: 'generating', chapter: n } })
    try {
      const quiz = await generateQuiz({ book_id: book.book_id, chapter: n, count: 10 })
      update({ quiz, studentAnswers: {} })
    } catch (e) {
      update({ quiz: { status: 'error', error: e.message, chapter: n } })
    }
  }

  const runFlashcards = async (n) => {
    update({
      activeChapter: n,
      activeTab: 'flashcards',
      flashcards: { status: 'generating', chapter: n }
    })
    try {
      const deck = await generateFlashcards({ book_id: book.book_id, chapter: n })
      update({ flashcards: { ...deck, status: 'ready' } })
    } catch (e) {
      update({ flashcards: { status: 'error', error: e.message, chapter: n } })
    }
  }

  return (
    <div className="h-screen flex flex-col bg-bg text-textp">
      <header className="flex items-center gap-5 px-5 py-3 border-b border-bg bg-surface">
        <button
          onClick={() => update({ surface: 'landing' })}
          className="font-pixel text-[9px] text-texts hover:text-textp transition-colors"
        >
          ← FRONT DOOR
        </button>
        <div className="font-display text-xl font-bold lowercase">grasp</div>
        <div className="flex-1" />
        <div className="flex items-center gap-3 min-w-[230px]">
          <span className="font-pixel text-[11px] text-arcade">LV.{lvl.level}</span>
          <div className="flex-1">
            <div className="font-pixel text-[7px] text-texts mb-1">
              XP {xp}
              {lvl.span ? ` / ${lvl.nextAt}` : ''}
            </div>
            <div className="h-2 bg-bg rounded overflow-hidden">
              <div className="h-full bg-xp" style={{ width: `${xpPct}%` }} />
            </div>
          </div>
        </div>
        <div className="text-center min-w-[64px]">
          <div className="font-pixel text-[7px] text-texts mb-1">GRASP</div>
          <div className="font-pixel text-[13px] text-mastery">{grasp}%</div>
        </div>
      </header>

      <div className="flex-1 flex min-h-0">
        <aside className="w-[260px] shrink-0 bg-surface border-r border-bg overflow-y-auto">
          <div className="p-4">
            <div className="font-display font-semibold text-sm leading-tight">
              {book?.book_summary?.title}
            </div>
            <div className="text-xs text-texts mb-4">
              {book?.book_summary?.author}
            </div>
            <div className="font-pixel text-[8px] text-texts mb-3">CHAPTERS · LEVELS</div>
            <ul className="space-y-2">
              {chapters.map((ch) => {
                const m = mastery[ch.number] || 0
                const active = state.activeChapter === ch.number
                return (
                  <li key={ch.number} className="group">
                    <button
                      onClick={() =>
                        update({ activeChapter: active ? null : ch.number })
                      }
                      title={
                        active
                          ? 'Answers limited to this chapter. Click to search the whole book'
                          : 'Click to limit answers to this chapter'
                      }
                      className={`w-full text-left rounded px-2 py-2 transition-colors ${
                        active ? 'bg-accent/20' : 'hover:bg-bg'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-pixel text-[8px] text-texts">
                          CH.{ch.number}
                        </span>
                        <span className="font-pixel text-[8px] text-mastery">
                          {m}%
                        </span>
                      </div>
                      <div className="text-xs text-textp mt-1 leading-snug">
                        {ch.title}
                      </div>
                      <div className="h-1.5 bg-bg rounded mt-1.5 overflow-hidden">
                        <div
                          className="h-full bg-mastery"
                          style={{ width: `${m}%` }}
                        />
                      </div>
                    </button>
                    <div className="mt-1 flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                      <button
                        onClick={() => runQuiz(ch.number)}
                        className="flex-1 font-pixel text-[7px] text-texts hover:text-textp py-1 rounded bg-bg/50"
                      >
                        QUIZ →
                      </button>
                      <button
                        onClick={() => runFlashcards(ch.number)}
                        className="flex-1 font-pixel text-[7px] text-texts hover:text-textp py-1 rounded bg-bg/50"
                      >
                        CARDS →
                      </button>
                    </div>
                  </li>
                )
              })}
            </ul>
          </div>
        </aside>

        <main className="flex-1 flex flex-col min-w-0">
          <TabSwitcher />
          <div className="flex-1 overflow-hidden">
            {state.activeTab === 'chat' && <ChatPanel />}
            {state.activeTab === 'notes' && <NotesPanel />}
            {state.activeTab === 'quiz' && <QuizPanel />}
            {state.activeTab === 'flashcards' && <FlashcardsPanel />}
            {state.activeTab === 'mindmap' && <MindmapPanel />}
            {state.activeTab === 'report' && <ReportPanel />}
            {state.activeTab === 'eval' && <EvaluationReport />}
          </div>
        </main>
      </div>
    </div>
  )
}
