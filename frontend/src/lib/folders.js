// Display text for a folder card: name + member count (singular/plural).
export function folderCardText(folder) {
  const n = (folder.book_ids || []).length
  return { name: folder.name, count: `${n} source${n === 1 ? '' : 's'}` }
}
