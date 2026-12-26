import { useEffect, useState } from 'react'
import { generateFlashcards } from '../api.js'
import { useApp } from '../context/AppContext.jsx'
import { advanceQueue, isDeckDone } from '../lib/flashcards.js'
import { grantFlashcardsXp } from '../lib/progress.js'

// Per-chapter flip-card review. Generated on demand (like Quiz); finishing a
// deck grants XP once (grantFlashcardsXp is idempotent per book:chapter, so the
// done-effect firing more than once is harmless). Never changes mastery.
export default function FlashcardsPanel() {
  const { state, update, setState } = useApp()
  const book = state.book
  const chapter = state.activeChapter
  const fc = state.flashcards

  const deckReady =
    fc && fc.status === 'ready' && fc.chapter === chapter && Array.isArray(fc.cards)
  const cards = deckReady ? fc.cards : []

  const [remaining, setRemaining] = useState([])
  const [flipped, setFlipped] = useState(false)

  // Reset the review queue whenever a fresh ready deck appears.
  useEffect(() => {
    if (deckReady) {
      setRemaining(cards.map((_, i) => i))
      setFlipped(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fc?.chapter, fc?.status, cards.length])

  // When the deck is finished, award its one-time XP.
  useEffect(() => {
    if (deckReady && cards.length > 0 && isDeckDone(remaining)) {
      setState((s) => ({
        ...s,
        progress: grantFlashcardsXp(s.progress, book.book_id, chapter)
      }))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [remaining, deckReady])

  const runGenerate = async (force = false) => {
    if (!chapter) return
    update({ flashcards: { status: 'generating', chapter } })
    try {
      const deck = await generateFlashcards({ book_id: book.book_id, chapter, force })
      update({ flashcards: { ...deck, status: 'ready' } })
    } catch (e) {
      update({ flashcards: { status: 'error', error: e.message, chapter } })
    }
  }

  const grade = (g) => {
    setRemaining((r) => advanceQueue(r, g))
    setFlipped(false)
  }

  const Centered = ({ children }) => (
    <div className="h-full flex items-center justify-center text-texts">
      <div className="text-center max-w-sm px-6">{children}</div>
    </div>
  )

  if (!book) return <Centered>Upload a source to make flashcards.</Centered>

  if (!chapter) {
    return (
      <Centered>
        <div className="text-textp mb-2">Flashcards are per chapter.</div>
        <div className="text-sm">
          Pick a chapter from the left rail, then generate a deck.
        </div>
      </Centered>
    )
  }

  if (fc && fc.status === 'generating' && fc.chapter === chapter) {
    return <Centered><div className="animate-pulse">Making flashcards…</div></Centered>
  }

  if (fc && fc.status === 'error' && fc.chapter === chapter) {
    return (
      <Centered>
        <div className="text-fail text-sm mb-3">Error: {fc.error}</div>
        <button
          onClick={() => runGenerate(false)}
          className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm"
        >
          Try again
        </button>
      </Centered>
    )
  }

  if (!deckReady) {
    return (
      <Centered>
        <div className="text-textp mb-2">Flashcards for Chapter {chapter}</div>
        <div className="text-sm mb-4">
          A quick deck of recall cards, generated from this chapter.
        </div>
        <button
          onClick={() => runGenerate(false)}
          className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm font-medium"
        >
          Generate flashcards
        </button>
      </Centered>
    )
  }

  if (cards.length === 0) {
    return (
      <Centered>
        <div className="text-textp mb-2">No cards for this chapter.</div>
        <div className="text-sm mb-4">
          There wasn&rsquo;t enough content to build a deck here.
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

  const done = cards.length - remaining.length

  if (isDeckDone(remaining)) {
    return (
      <Centered>
        <div className="font-pixel text-[11px] text-mastery mb-2">DECK COMPLETE</div>
        <div className="text-sm mb-4">
          You went through all {cards.length} cards. +15 XP earned for this chapter.
        </div>
        <div className="flex gap-2 justify-center">
          <button
            onClick={() => {
              setRemaining(cards.map((_, i) => i))
              setFlipped(false)
            }}
            className="px-4 py-2 bg-accent hover:bg-accent/90 text-white rounded-lg text-sm"
          >
            Review again
          </button>
          <button
            onClick={() => runGenerate(true)}
            className="text-xs px-3 py-1.5 rounded bg-surface hover:bg-accent/20 text-texts hover:text-textp border border-bg"
          >
            New deck
          </button>
        </div>
      </Centered>
    )
  }

  const card = cards[remaining[0]]

  return (
    <div className="h-full flex flex-col p-6">
      <div className="flex items-center justify-between mb-4">
        <div className="text-sm text-texts">
          Flashcards · {fc.chapter_title || `Chapter ${chapter}`}
        </div>
        <div className="font-pixel text-[9px] text-texts">
          {done} / {cards.length}
        </div>
      </div>

      <button
        onClick={() => setFlipped((f) => !f)}
        className="flex-1 w-full max-w-2xl mx-auto rounded-2xl border border-surface bg-surface hover:border-accent/50 transition-colors flex items-center justify-center p-8 text-center"
      >
        <div>
          <div className="text-lg text-textp leading-relaxed whitespace-pre-wrap">
            {flipped ? card.back : card.front}
          </div>
          <div className="font-pixel text-[8px] text-texts mt-6">
            {flipped ? 'BACK' : 'CLICK TO FLIP'}
          </div>
        </div>
      </button>

      <div className="mt-5 flex gap-3 max-w-2xl mx-auto w-full">
        <button
          onClick={() => grade('again')}
          className="flex-1 py-3 rounded-lg border border-bg bg-bg/60 text-texts hover:text-textp text-sm font-medium"
        >
          Again
        </button>
        <button
          onClick={() => grade('know')}
          className="flex-1 py-3 rounded-lg bg-mastery/20 border border-mastery/40 text-mastery hover:bg-mastery/30 text-sm font-medium"
        >
          Know it
        </button>
      </div>
    </div>
  )
}
