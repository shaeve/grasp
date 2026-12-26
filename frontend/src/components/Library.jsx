import { sourceCardText } from '../lib/library.js'

// The shelf on the Landing: every uploaded source as a card. Click a card to
// open it; the × deletes it (with a confirm). Never locks or hides anything.
export default function Library({ books, activeId, onOpen, onDelete }) {
  if (!books || books.length === 0) return null

  return (
    <div className="mb-10">
      <div className="font-pixel text-[10px] text-texts mb-3 tracking-wider">
        YOUR LIBRARY
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {books.map((book) => {
          const { title, byline, meta } = sourceCardText(book)
          const active = book.book_id === activeId
          return (
            <div
              key={book.book_id}
              className={`group relative rounded-xl border p-4 cursor-pointer transition-colors ${
                active
                  ? 'border-accent bg-accent/10'
                  : 'border-surface bg-surface hover:border-accent/60'
              }`}
              onClick={() => onOpen(book)}
            >
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  if (
                    window.confirm(`Delete "${title}"? This also removes its notes and quizzes.`)
                  ) {
                    onDelete(book.book_id)
                  }
                }}
                title="Delete this source"
                className="absolute top-2 right-2 w-6 h-6 rounded text-texts opacity-0 group-hover:opacity-100 hover:text-fail hover:bg-bg transition-opacity"
              >
                ×
              </button>
              <div className="font-display font-semibold text-textp pr-6 leading-snug line-clamp-2">
                {title}
              </div>
              {byline && (
                <div className="text-xs text-texts mt-1 truncate">{byline}</div>
              )}
              <div className="text-xs text-texts mt-2">{meta}</div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
