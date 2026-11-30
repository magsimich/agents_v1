import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import AppLayout from './components/layout/AppLayout'
import Ocean from './pages/Ocean'
import Cards from './pages/Cards'
import Skills from './pages/Skills'
import Overview from './pages/Overview'
import Agents from './pages/Agents'
import AgentDetail from './pages/AgentDetail'
import CreateAgent from './pages/CreateAgent'
import Tasks from './pages/Tasks'
import Activity from './pages/Activity'
import Analytics from './pages/Analytics'
import Workspace from './pages/Workspace'
import Settings from './pages/Settings'

function Page({ children }: { children: React.ReactNode }) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.22 }}>
      {children}
    </motion.div>
  )
}

export default function App() {
  const loc = useLocation()
  return (
    <Routes>
      {/* Главный экран — океан с агентами. Весь остальной функционал живёт за кнопкой «Настройки». */}
      <Route path="/" element={<Ocean />} />
      <Route path="/cards" element={<Cards />} />
      <Route path="/skills" element={<Skills />} />
      <Route element={<AppLayout />}>
        <Route path="/overview" element={<Page key="o"><Overview /></Page>} />
        <Route path="/agents" element={<Page key="a"><Agents /></Page>} />
        <Route path="/agents/new" element={<Page key="n"><CreateAgent /></Page>} />
        <Route path="/agents/:id" element={<Page key={loc.pathname}><AgentDetail /></Page>} />
        <Route path="/tasks" element={<Page key="t"><Tasks /></Page>} />
        <Route path="/activity" element={<Page key="ac"><Activity /></Page>} />
        <Route path="/analytics" element={<Page key="an"><Analytics /></Page>} />
        <Route path="/workspace" element={<Page key="w"><Workspace /></Page>} />
        <Route path="/settings" element={<Page key="s"><Settings /></Page>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
