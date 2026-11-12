import { AppProviders } from './app/AppProviders'
import { pageHref, useRoute, type Route } from './app/router'
import { Shell } from './app/Shell'
import { t } from './i18n'
import { AlertsPage } from './pages/AlertsPage'
import { ComparisonPage } from './pages/ComparisonPage'
import { DemoPage } from './pages/DemoPage'
import { EnergyPage } from './pages/EnergyPage'
import { FloorPage } from './pages/FloorPage'
import { HistoryPage } from './pages/HistoryPage'
import { RoomPage } from './pages/RoomPage'
import { SettingsPage } from './pages/SettingsPage'
import { SimulationPage } from './pages/SimulationPage'
import './App.css'
import './dashboard.css'

function App() {
  return (
    <AppProviders>
      <Routes />
    </AppProviders>
  )
}

function Routes() {
  const route = useRoute()
  return <Shell route={route}><Page route={route} /></Shell>
}

function Page({ route }: { route: Route }) {
  switch (route.name) {
    case 'floor': return <FloorPage />
    case 'room': return <RoomPage key={route.roomId} roomId={route.roomId} />
    case 'history': return <HistoryPage />
    case 'simulation': return <SimulationPage />
    case 'energy': return <EnergyPage />
    case 'comparison': return <ComparisonPage />
    case 'alerts': return <AlertsPage />
    case 'settings': return <SettingsPage />
    case 'demo': return <DemoPage />
    case 'notFound': return <NotFound />
  }
}

function NotFound() {
  return (
    <div className="page">
      <h1 className="page-title">{t('shell.notFound')}</h1>
      <a href={pageHref('floor')}>{t('shell.backToFloor')}</a>
    </div>
  )
}

export default App
