// Pure review-queue logic for a flashcard deck.
// `remaining` is the list of card indices still to study, front of list = current.

// Advance after grading the current card: "know" drops it; "again" sends it to
// the back so it comes around again before the deck is done.
export function advanceQueue(remaining, grade) {
  if (grade === 'again') return [...remaining.slice(1), remaining[0]]
  return remaining.slice(1)
}

export function isDeckDone(remaining) {
  return remaining.length === 0
}
