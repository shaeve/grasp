import { expect, test } from 'vitest'
import { layoutGraph } from './mindmap.js'

const finite = (n) => Number.isFinite(n)

test('every node gets finite coords inside the viewport', () => {
  const nodes = [
    { id: 'a', label: 'A', chapter: 1 },
    { id: 'b', label: 'B', chapter: 1 },
    { id: 'c', label: 'C', chapter: 2 }
  ]
  const { positioned } = layoutGraph(nodes, [], { width: 800, height: 600 })
  expect(positioned).toHaveLength(3)
  for (const n of positioned) {
    expect(finite(n.x) && finite(n.y)).toBe(true)
    expect(n.x >= 0 && n.x <= 800 && n.y >= 0 && n.y <= 600).toBe(true)
  }
})

test('single node is placed (no NaN)', () => {
  const { positioned } = layoutGraph([{ id: 'a', label: 'A', chapter: 1 }], [], {
    width: 400,
    height: 400
  })
  expect(finite(positioned[0].x) && finite(positioned[0].y)).toBe(true)
})

test('links resolve to node coords and drop unknown endpoints', () => {
  const nodes = [
    { id: 'a', label: 'A', chapter: 1 },
    { id: 'b', label: 'B', chapter: 1 }
  ]
  const edges = [
    { source: 'a', target: 'b', label: 'r' },
    { source: 'a', target: 'zzz', label: 'x' }
  ]
  const { links } = layoutGraph(nodes, edges, { width: 800, height: 600 })
  expect(links).toHaveLength(1)
  expect(finite(links[0].x1) && finite(links[0].y2)).toBe(true)
})

test('empty graph yields empty layout', () => {
  expect(layoutGraph([], [], { width: 800, height: 600 })).toEqual({
    positioned: [],
    links: []
  })
})
