import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

// Map Markdown elements onto the app's Tailwind theme (no typography plugin), so
// generated content (chat answers, study notes) renders as clean prose instead
// of raw ** and - markup. Shared by ChatPanel and NotesPanel.
export const mdComponents = {
  p: (props) => <p className="mb-2 last:mb-0" {...props} />,
  strong: (props) => <strong className="font-semibold text-textp" {...props} />,
  em: (props) => <em className="italic" {...props} />,
  ul: (props) => <ul className="list-disc ml-5 mb-2 space-y-1" {...props} />,
  ol: (props) => <ol className="list-decimal ml-5 mb-2 space-y-1" {...props} />,
  li: (props) => <li className="leading-relaxed" {...props} />,
  blockquote: (props) => (
    <blockquote
      className="border-l-2 border-accent/40 pl-3 italic text-texts my-2"
      {...props}
    />
  ),
  code: ({ inline, ...props }) =>
    inline ? (
      <code
        className="px-1 py-0.5 rounded bg-bg text-accent text-[0.85em] font-mono"
        {...props}
      />
    ) : (
      <code
        className="block p-2 rounded bg-bg text-[0.85em] font-mono overflow-x-auto my-2"
        {...props}
      />
    ),
  h1: (props) => <h3 className="font-semibold text-base mt-3 mb-1" {...props} />,
  h2: (props) => <h3 className="font-semibold text-base mt-3 mb-1" {...props} />,
  h3: (props) => <h3 className="font-semibold text-sm mt-3 mb-1" {...props} />,
  a: (props) => <a className="text-accent underline" {...props} />,
}

export default function Prose({ children }) {
  return (
    <div className="markdown-body">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
        {children}
      </ReactMarkdown>
    </div>
  )
}
