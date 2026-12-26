import { expect, test } from 'vitest'
import { folderCardText } from './folders.js'

test('folderCardText singular/plural/empty', () => {
  expect(folderCardText({ name: 'F', book_ids: ['a'] })).toEqual({ name: 'F', count: '1 source' })
  expect(folderCardText({ name: 'G', book_ids: ['a', 'b'] })).toEqual({ name: 'G', count: '2 sources' })
  expect(folderCardText({ name: 'H' })).toEqual({ name: 'H', count: '0 sources' })
})
