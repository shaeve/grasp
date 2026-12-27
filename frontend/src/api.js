const BASE = '/api'

async function jsonFetch(url, opts = {}) {
  const res = await fetch(BASE + url, opts)
  if (!res.ok) {
    const err = await res.text()
    throw new Error(err || `HTTP ${res.status}`)
  }
  return res.json()
}

export function uploadBook(file, onProgress) {
  const fd = new FormData()
  fd.append('file', file)
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', BASE + '/upload')
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) {
        onProgress(Math.round((e.loaded * 100) / e.total))
      }
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText))
        } catch (e) {
          reject(e)
        }
      } else {
        reject(new Error(xhr.responseText || `HTTP ${xhr.status}`))
      }
    }
    xhr.onerror = () => reject(new Error('Network error'))
    xhr.send(fd)
  })
}

export const listBooks = () => jsonFetch('/books')

export const deleteBook = (id) => jsonFetch('/book/' + id, { method: 'DELETE' })

export const chat = (payload) =>
  jsonFetch('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

// Streaming chat over SSE (POST /chat/stream). Reads the backend's
// `data: {...}` frames: token frames ({token, done:false}) call onToken; the
// terminating frame ({done:true, answer, citations, confidence,
// citation_warning, refused}) — or a refusal frame — calls onFinal. The session
// id comes back in the X-Session-Id header (and in the refusal frame).
export async function chatStream(payload, { onToken, onFinal, onError } = {}) {
  try {
    const res = await fetch(BASE + '/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
    if (!res.ok || !res.body) {
      const err = await res.text().catch(() => '')
      throw new Error(err || `HTTP ${res.status}`)
    }
    const headerSession = res.headers.get('X-Session-Id') || payload.session_id || null
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      let sep
      while ((sep = buf.indexOf('\n\n')) !== -1) {
        const raw = buf.slice(0, sep)
        buf = buf.slice(sep + 2)
        const dataLine = raw.split('\n').find((l) => l.startsWith('data:'))
        if (!dataLine) continue
        const json = dataLine.slice(5).trim()
        if (!json) continue
        let frame
        try {
          frame = JSON.parse(json)
        } catch {
          continue
        }
        if (frame.done) {
          onFinal?.({ ...frame, session_id: frame.session_id || headerSession })
          return
        }
        if (frame.token != null) onToken?.(frame.token)
      }
    }
  } catch (e) {
    if (onError) onError(e)
    else throw e
  }
}

export const generateQuiz = (payload) =>
  jsonFetch('/quiz/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

export const checkAnswer = (payload) =>
  jsonFetch('/quiz/check', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

export const suggestQuestions = (payload) =>
  jsonFetch('/suggest-questions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

export const generateNotes = (payload) =>
  jsonFetch('/notes/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

export const getNotes = (bookId) => jsonFetch('/notes/' + bookId)

export const generateFlashcards = (payload) =>
  jsonFetch('/flashcards/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

export const getFlashcards = (bookId, chapter) =>
  jsonFetch('/flashcards/' + bookId + '/' + chapter)

export const generateMindmap = (payload) =>
  jsonFetch('/mindmap/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  })

export const getMindmap = (bookId) => jsonFetch('/mindmap/' + bookId)

// ---- folders ---------------------------------------------------------------
const jsonPost = (url, payload) =>
  jsonFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload || {})
  })

export const createFolder = (name) => jsonPost('/folders', { name })
export const listFolders = () => jsonFetch('/folders')
export const getFolder = (id) => jsonFetch('/folders/' + id)
export const addFolderMember = (id, bookId) =>
  jsonPost('/folders/' + id + '/members', { book_id: bookId })
export const removeFolderMember = (id, bookId) =>
  jsonFetch('/folders/' + id + '/members/' + bookId, { method: 'DELETE' })
export const deleteFolder = (id) => jsonFetch('/folders/' + id, { method: 'DELETE' })
export const folderChat = (id, message) => jsonPost('/folders/' + id + '/chat', { message })
export const generateFolderNotes = (id, force = false) =>
  jsonPost('/folders/' + id + '/notes/generate', { force })
export const getFolderNotes = (id) => jsonFetch('/folders/' + id + '/notes')

// LLM provider settings
export const getLlmSettings = () => jsonFetch('/settings/llm')
export const putLlmSettings = (body) =>
  jsonFetch('/settings/llm', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
export const testLlmSettings = (body) => jsonPost('/settings/llm/test', body)

// Observability (#7): read-only telemetry for the Insights dashboard.
export const getObservabilitySummary = () => jsonFetch('/observability/summary')
export const getObservabilityEvents = (limit = 100) =>
  jsonFetch('/observability/events?limit=' + limit)

// Study report: ask the backend for a short LLM study-plan paragraph,
// grounded in the numbers the frontend already computed.
export const getStudyPlan = (facts) => jsonPost('/report/study-plan', facts)
