import Landing from './components/Landing.jsx'
import Hub from './components/Hub.jsx'
import { useApp } from './context/AppContext.jsx'

export default function App() {
  const { state } = useApp()

  // The hub only exists for a loaded book; everything else is the front door.
  if (state.surface !== 'hub' || !state.book) {
    return <Landing />
  }

  return <Hub />
}
