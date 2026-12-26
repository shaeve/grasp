import { createContext, useContext, useEffect, useState } from 'react'

const AppCtx = createContext(null)

const STORAGE_KEY = 'book-professor-state-v1'

const initial = {
  book: null,
  activeChapter: null,
  chat: { messages: [], sessionId: null },
  quiz: null,
  notes: null,
  flashcards: null,
  mindmap: null,
  activeFolder: null,
  studentAnswers: {},
  activeTab: 'chat',
  surface: 'landing',
  progress: { mastery: {}, xp: 0, notesGranted: [], flashcardsGranted: [] }
}

export function AppProvider({ children }) {
  const [state, setState] = useState(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY)
      if (saved) return { ...initial, ...JSON.parse(saved) }
    } catch (e) {
      // ignore
    }
    return initial
  })

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
    } catch (e) {
      // ignore quota / serialization errors
    }
  }, [state])

  const update = (patch) => setState((s) => ({ ...s, ...patch }))
  const reset = () => setState(initial)

  return (
    <AppCtx.Provider value={{ state, setState, update, reset }}>
      {children}
    </AppCtx.Provider>
  )
}

export const useApp = () => useContext(AppCtx)
