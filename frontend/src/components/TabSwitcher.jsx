import { useApp } from '../context/AppContext.jsx'

const TABS = [
  { key: 'chat', label: 'Chat' },
  { key: 'notes', label: 'Notes' },
  { key: 'quiz', label: 'Quiz' },
  { key: 'flashcards', label: 'Flashcards' },
  { key: 'mindmap', label: 'Mindmap' },
  { key: 'report', label: 'Report' },
  { key: 'eval', label: 'Evaluation Report' }
]

export default function TabSwitcher() {
  const { state, update } = useApp()
  return (
    <div className="flex border-b border-bg bg-surface px-4 no-print">
      {TABS.map((t) => (
        <button
          key={t.key}
          onClick={() => update({ activeTab: t.key })}
          className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
            state.activeTab === t.key
              ? 'border-accent text-textp'
              : 'border-transparent text-texts hover:text-textp'
          }`}
        >
          {t.label}
        </button>
      ))}
    </div>
  )
}
