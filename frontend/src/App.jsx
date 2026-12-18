import { useEffect, useState } from 'react'
import LandingPage from './components/landing/LandingPage'
import AppShell from './components/dashboard/AppShell'
import OverviewPage from './pages/OverviewPage'
import ComplaintsPage from './pages/ComplaintsPage'
import IntelligencePage from './pages/IntelligencePage'
import { InvestigationsPage, ResolutionsPage } from './pages/WorkflowPages'
import MemoryPage from './pages/MemoryPage'
import { api } from './services/api'

export default function App() {
  const [path, setPath] = useState(() => window.location.pathname || '/')
  const [complaints, setComplaints] = useState([])
  const [backendState, setBackendState] = useState(false)
  const [selectedComplaint, setSelectedComplaint] = useState(() => new URLSearchParams(window.location.search).get('complaint') || '')

  useEffect(() => {
    const handleHistory = () => {
      setPath(window.location.pathname || '/')
      setSelectedComplaint(new URLSearchParams(window.location.search).get('complaint') || '')
    }
    window.addEventListener('popstate', handleHistory)
    return () => window.removeEventListener('popstate', handleHistory)
  }, [])

  useEffect(() => {
    if (path === '/') return
    api.getComplaints({ limit: 100 }).then(data => { setComplaints(data.items || []); setBackendState(true) }).catch(() => setBackendState(false))
  }, [path])

  const navigate = target => {
    window.history.pushState({}, '', target)
    setPath(target.split('?')[0])
    setSelectedComplaint(new URLSearchParams(target.split('?')[1] || '').get('complaint') || '')
  }
  const openApp = () => navigate('/overview')
  const selectComplaint = id => { if (id) navigate(`/intelligence?complaint=${encodeURIComponent(id)}`) }
  if (path === '/') return <LandingPage onOpenApp={openApp} onGoHome={() => navigate('/')} />

  const page = ['overview', 'complaints', 'intelligence', 'investigations', 'resolutions', 'memory'].includes(path.slice(1)) ? path.slice(1) : 'overview'
  const body = page === 'overview' ? <OverviewPage onSelectComplaint={selectComplaint} /> : page === 'complaints' ? <ComplaintsPage selectedId={selectedComplaint} onSelect={selectComplaint} /> : page === 'intelligence' ? <IntelligencePage complaints={complaints} initialId={selectedComplaint} /> : page === 'investigations' ? <InvestigationsPage complaints={complaints} /> : page === 'resolutions' ? <ResolutionsPage complaints={complaints} /> : <MemoryPage />
  return <AppShell page={page} setPage={nextPage => navigate(`/${nextPage}`)} backendState={backendState} onBack={() => navigate('/')}>{body}</AppShell>
}
