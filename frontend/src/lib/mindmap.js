// Deterministic, dependency-light layout for the concept map.
// Concepts are clustered by chapter around a ring; each cluster spreads its
// nodes on a small circle. Pure function — every node gets finite, in-viewport
// coords, and links to unknown nodes are dropped.

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v))

export function layoutGraph(nodes, edges = [], { width = 800, height = 600 } = {}) {
  if (!nodes || nodes.length === 0) return { positioned: [], links: [] }

  const cx = width / 2
  const cy = height / 2
  const ringR = Math.min(width, height) * 0.34
  const clusterR = Math.min(width, height) * 0.12

  // Chapters in first-seen order become cluster slots on the ring.
  const chapters = []
  for (const n of nodes) {
    if (!chapters.includes(n.chapter)) chapters.push(n.chapter)
  }
  const clusterCenter = (chapter) => {
    if (chapters.length === 1) return { cx, cy }
    const i = chapters.indexOf(chapter)
    const a = (2 * Math.PI * i) / chapters.length
    return { cx: cx + ringR * Math.cos(a), cy: cy + ringR * Math.sin(a) }
  }

  // Index of each node within its chapter cluster, and the cluster size.
  const perChapter = {}
  for (const n of nodes) perChapter[n.chapter] = (perChapter[n.chapter] || 0) + 1
  const seenInChapter = {}

  const positioned = nodes.map((n) => {
    const center = clusterCenter(n.chapter)
    const m = perChapter[n.chapter]
    const j = seenInChapter[n.chapter] || 0
    seenInChapter[n.chapter] = j + 1
    let x = center.cx
    let y = center.cy
    if (m > 1) {
      const a = (2 * Math.PI * j) / m
      x = center.cx + clusterR * Math.cos(a)
      y = center.cy + clusterR * Math.sin(a)
    }
    return { ...n, x: clamp(x, 0, width), y: clamp(y, 0, height) }
  })

  const posById = {}
  for (const p of positioned) posById[p.id] = p

  const links = []
  for (const e of edges) {
    const a = posById[e.source]
    const b = posById[e.target]
    if (!a || !b) continue
    links.push({ ...e, x1: a.x, y1: a.y, x2: b.x, y2: b.y })
  }

  return { positioned, links }
}
