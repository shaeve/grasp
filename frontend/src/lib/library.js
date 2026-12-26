// Pure presentation helpers for the Landing's Library (shelf of sources).
// No React here so it stays unit-testable.

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

// Derive a source card's display strings from a book meta (as GET /books
// returns it). Degrades to safe defaults when fields are missing so an old or
// partial meta never crashes the shelf.
export function sourceCardText(book) {
  const summary = book?.book_summary || {}
  const chapters = book?.chapters?.length || 0
  const pages = book?.page_count || 0
  return {
    title: summary.title || 'Untitled',
    byline: summary.author || summary.domain || '',
    meta: `${plural(chapters, 'chapter')} · ${plural(pages, 'page')}`
  }
}
