import Landing from './components/Landing.jsx'
import Hub from './components/Hub.jsx'
import FolderView from './components/FolderView.jsx'
import { useApp } from './context/AppContext.jsx'

export default function App() {
  const { state } = useApp()

  // A folder surface studies across several sources; the hub is a single
  // book's study space; everything else is the front door.
  if (state.surface === 'folder' && state.activeFolder) {
    return <FolderView />
  }
  if (state.surface !== 'hub' || !state.book) {
    return <Landing />
  }

  return <Hub />
}
