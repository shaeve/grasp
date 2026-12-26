import { folderCardText } from '../lib/folders.js'

// A folder tile in the Library: name + member count, open on click, × to delete.
export default function FolderCard({ folder, onOpen, onDelete }) {
  const { name, count } = folderCardText(folder)
  return (
    <div
      onClick={() => onOpen(folder)}
      className="group relative text-left p-4 rounded-xl border border-surface bg-surface/40 hover:border-accent cursor-pointer transition-colors"
    >
      <div className="text-xl mb-1">📂</div>
      <div className="font-display font-semibold text-textp truncate pr-5">{name}</div>
      <div className="text-xs text-texts mt-0.5">{count}</div>
      <button
        onClick={(e) => {
          e.stopPropagation()
          if (confirm(`Delete folder "${name}"? Its sources stay in your library.`)) {
            onDelete(folder.id)
          }
        }}
        className="absolute top-2 right-2 text-texts/50 hover:text-fail opacity-0 group-hover:opacity-100 transition-opacity"
        aria-label="Delete folder"
      >
        ×
      </button>
    </div>
  )
}
