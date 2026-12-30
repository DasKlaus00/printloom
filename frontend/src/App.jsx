import React, { useState, useEffect, useCallback, Component, Suspense } from 'react'
import { isChunkLoadError, reloadOnceForStaleChunk,
         reloadForVersionChange, clearVersionReloads } from './services/reloadGuard'
import { tr as translate } from './services/i18n'

class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }
  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }
  componentDidCatch(error) {
    // Stale-Chunk nach Update (alter Tab lädt gelöschtes Asset) → einmal hart neu laden
    // holt die frische Version. reset() würde nur neu rendern und wieder scheitern.
    if (isChunkLoadError(error)) reloadOnceForStaleChunk()
  }
  render() {
    if (this.state.hasError) {
      const stale = isChunkLoadError(this.state.error)
      return (
        <div className="p-6 space-y-3">
          {/* Klassen-Komponente → kein Hook; das freie tr() aus i18n greift trotzdem. */}
          <p className="text-red-400 font-semibold text-sm">
            {stale ? translate('Neue Version verfügbar') : translate('Fehler auf dieser Seite')}
          </p>
          <p className="text-surface-500 text-xs font-mono">
            {stale ? translate('Die App wurde aktualisiert — bitte neu laden.') : String(this.state.error)}
          </p>
          {/* Echter Seiten-Reload (nicht nur Re-Render) → holt frische index.html + Assets. */}
          <button onClick={() => window.location.reload()} className="btn-secondary text-xs">{translate('Neu laden')}</button>
        </div>
      )
    }
    return this.props.children
  }
}
import Navigation from './components/Navigation'
import ChoiceHost from './components/ChoiceHost'
import Dashboard from './pages/Dashboard'           // Landing-Seite → eager
import { SETUP_DONE_KEY } from './services/constants'
import { PAGES, PAGE_TO_PATH, pageForPath, pageTitle } from './services/pages'

/* Alle übrigen Seiten lazy: jede landet als eigener Chunk und wird erst beim
   ersten Aufruf geladen → deutlich kleineres Start-Bundle. */
const Configuration   = React.lazy(() => import('./pages/Configuration'))
const FileLibrary     = React.lazy(() => import('./pages/FileLibrary'))
const FilamentLibrary = React.lazy(() => import('./pages/FilamentLibrary'))
const RackManager     = React.lazy(() => import('./pages/RackManager'))
const Drucker         = React.lazy(() => import('./pages/Drucker'))
const Kalibrierung    = React.lazy(() => import('./pages/Kalibrierung'))
const AutoFarm        = React.lazy(() => import('./pages/AutoFarm'))
const Steuerung       = React.lazy(() => import('./pages/Steuerung'))
const System          = React.lazy(() => import('./pages/System'))
const AiAccess        = React.lazy(() => import('./pages/AiAccess'))
const SequenceEditor  = React.lazy(() => import('./pages/SequenceEditor'))
const Profiles        = React.lazy(() => import('./pages/Profiles'))
const FileAnalyzer    = React.lazy(() => import('./pages/FileAnalyzer'))
const AmsDiagnostics  = React.lazy(() => import('./pages/AmsDiagnostics'))
const Setup           = React.lazy(() => import('./pages/Setup'))
const Projekt         = React.lazy(() => import('./pages/Projekt'))
const History         = React.lazy(() => import('./pages/History'))
const Library         = React.lazy(() => import('./pages/Library'))
import { healthService, systemService, deviceService, printerService } from './services/api'
import { PageActiveContext } from './services/useAutoRefresh'
import Toaster from './components/Toaster'
import { TakenUndoList } from './components/Taken'
import WhatsNew from './components/WhatsNew'
import PowerToggle from './components/PowerToggle'
import EmergencyStop from './components/EmergencyStop'
import ArmOwnerBanner from './components/ArmOwnerBanner'
import ThemeToggle from './components/ThemeToggle'
import { learnFromAms } from './services/amsLearn'
import { useLanguage } from './services/i18n'
import { useFarmStatusStream } from './services/useFarmStatusStream'
import { useTodo } from './services/useTodo'
import { tabTitle, farmTitleState } from './services/tabTitle'
import { navCompact, NAV_KEY, NAV_AUTO_MAX } from './services/navState'
import { VERSION } from './version'
import { withBase, stripBase } from './services/basePath'
import { isFarmPrinter } from './services/farmPrinter'
import Icon from './components/Icon'

/* Adressen, Titel und Seitenleiste kommen aus services/pages.js (eine Tabelle). */
const pageFromPath = () => pageForPath(stripBase(window.location.pathname))

// Seite → Komponente; welche Seiten es gibt, sagt services/pages.js (pages.test.js
// prüft, dass jede dort genannte Seite hier eine Komponente hat).
const PAGE_COMPONENTS = {
  dashboard: Dashboard, files: FileLibrary, filamente: FilamentLibrary, analyze: FileAnalyzer,
  diagnose: AmsDiagnostics, steuerung: Steuerung, autofarm: AutoFarm, history: History,
  library: Library, projekt: Projekt, rack: RackManager, drucker: Drucker, kalibrierung: Kalibrierung,
  configuration: Configuration, system: System, sequence: SequenceEditor, profiles: Profiles,
  setup: Setup, ai: AiAccess,
}

/* ── Multi-target status pills (printer · klipper · server) ──── */
// Ruhige Marke mit Punkt; bei Problemen färbt sich der Text und das Wort steht dabei.
const STATUS_STYLES = {
  online:       { dot: 'dot-green', cls: '' },
  stale:        { dot: 'dot-amber', cls: 'text-amber-300 border-amber-700' },
  unauth:       { dot: 'dot-amber', cls: 'text-amber-300 border-amber-700' },
  offline:      { dot: 'dot-red',   cls: 'text-red-300 border-red-700' },
  unconfigured: { dot: 'dot-gray',  cls: '' },
  unknown:      { dot: 'dot-gray',  cls: '' },
}

// Zustand im Tooltip in der Sprache der Oberfläche (bis v1.1.88 das rohe Wort).
const STATUS_TEXT = {
  online: 'verbunden', stale: 'nicht bereit', unauth: 'nicht angemeldet', offline: 'nicht erreichbar',
  unconfigured: 'nicht eingerichtet', unknown: 'unbekannt',
}

function StatusPill({ label, target }) {
  const { tr } = useLanguage()
  const status = target?.status || 'unknown'
  const st = STATUS_STYLES[status] || STATUS_STYLES.unknown
  const bad = ['stale', 'unauth', 'offline'].includes(status)
  const detail = target?.detail ? ` — ${tr(target.detail)}` : ''
  return (
    <div
      title={`${label}: ${tr(STATUS_TEXT[status] || STATUS_TEXT.unknown)}${detail}`}
      className={`pill ${st.cls}`}
    >
      <span className={`dot ${st.dot}`} />
      <span className="hidden sm:inline">{label}{bad && <span className="hidden quer:inline">: {tr(STATUS_TEXT[status])}</span>}</span>
      <span className="sr-only">{`${label}: ${tr(STATUS_TEXT[status] || STATUS_TEXT.unknown)}`}</span>
    </div>
  )
}

/* Platzhalter in der Form einer Seite, erst nach 190 ms sichtbar (Design 06, M09) */
function PageFallback() {
  return (
    <div className="space-y-4" aria-hidden="true">
      <div className="skeleton h-10 w-56" />
      <div className="skeleton h-px w-full !bg-rule" />
      <div className="skeleton h-28 w-full" />
      <div className="skeleton h-64 w-full" />
    </div>
  )
}

function App() {
  const { tr } = useLanguage()
  const [currentPage, setCurrentPageState] = useState(() => pageFromPath())
  // Track which pages have been visited so we can keep them mounted once loaded
  const [visitedPages, setVisitedPages]     = useState(() => new Set([pageFromPath()]))
  const [online, setOnline]                 = useState(null)
  const [wasOffline, setWasOffline] = useState(false)   // nach einem Ausfall: Neuladen anbieten
  const [targets, setTargets]               = useState(null)
  const [updateAvailable, setUpdateAvailable] = useState(false)
  const [updateOverlay,   setUpdateOverlay]   = useState(null)  // null | 'running' | 'done'
  const [farmStatus,      setFarmStatus]      = useState(null)  // für den Start-Countdown im Header
  const [clock,           setClock]           = useState(() => new Date())
  // Server meldet eine andere Version, Neuladen half aber nicht → Cache klemmt.
  const [stuckVersion,    setStuckVersion]    = useState(null)
  // Unlesbare Datendateien (seit v1.1.48): einmal beim Start und nach jeder Meldung
  // eines Aufrufs (api.js wirft dann „printloom:brokenFile") neu fragen.
  const [brokenFiles, setBrokenFiles] = useState([])
  useEffect(() => {
    const check = () => systemService.dataFiles()
      .then(r => setBrokenFiles((r.data?.files || []).filter(f => f.broken).map(f => f.file)))
      .catch(e => console.warn('Datenspeicher nicht geprüft:', e?.message || e))
    check()
    window.addEventListener('printloom:brokenFile', check)
    return () => window.removeEventListener('printloom:brokenFile', check)
  }, [])
  // Leiste: schmal oder breit (services/navState.js), bis 640 px eine Schublade.
  const readNavChoice = () => { try { return localStorage.getItem(NAV_KEY) } catch { return null } }
  const [navCollapsed, setNavCollapsed] = useState(() => navCompact(readNavChoice(), window.innerWidth))
  useEffect(() => {
    const mq = window.matchMedia?.(`(max-width: ${NAV_AUTO_MAX}px)`)
    if (!mq) return undefined
    const onChange = () => setNavCollapsed(navCompact(readNavChoice(), window.innerWidth))
    mq.addEventListener?.('change', onChange)
    return () => mq.removeEventListener?.('change', onChange)
  }, [])
  const [navOpenMobile, setNavOpenMobile] = useState(false)
  const toggleNav = useCallback(() => {
    // Bis 640 px öffnet die Taste „Menü“ die Schublade, sonst wechselt die Leiste die Breite.
    if (window.matchMedia?.('(max-width: 640px)').matches) { setNavOpenMobile(v => !v); return }
    setNavCollapsed(v => {
      const next = !v
      try { localStorage.setItem(NAV_KEY, next ? '1' : '0') } catch { /* Privatmodus */ }
      return next
    })
  }, [])

  /* ── Geteilter Farm-Status (Singleton-WS) — nur für den Header-Countdown ── */
  useFarmStatusStream(setFarmStatus)
  // „Zu tun“: eine Quelle für die Liste in Auto Farm und die Zahl im Menü.
  const { todo, publishRack } = useTodo(farmStatus)
  const startCountdown = farmStatus?.running ? (farmStatus?.start_countdown ?? 0) : 0

  /* ── Uhr in der Kopfleiste (lokale Zeit, minütlich) ───────── */
  useEffect(() => {
    const t = setInterval(() => setClock(new Date()), 10000)
    return () => clearInterval(t)
  }, [])

  /* ── Aus dem aktiven AMS lernen (global): neue Material+Farbe-Kombis zur
        Filament-Bibliothek hinzufügen + unten toasten. Läuft, solange offen. ── */
  useEffect(() => {
    let cancelled = false
    let bambuId = null
    const readAndLearn = async () => {
      try {
        if (bambuId == null) {
          const d = await deviceService.listDevices()
          bambuId = (d.data ?? []).find(x => x.device_type === 'bambu_lab')?.id ?? null
        }
        if (bambuId == null || cancelled) return
        const r = await printerService.getStatus(bambuId)
        const slots = []
        for (const unit of (r.data?.ams?.ams ?? [])) {
          for (const tray of (unit.tray ?? [])) {
            const type = tray.tray_type || tray.tray_sub_brands || ''
            if (type) slots.push({ type, color: (tray.tray_color || '').replace('#', '').slice(0, 6) })
          }
        }
        if (!cancelled) learnFromAms(slots)
      } catch { /* offline → später wieder */ }
    }
    readAndLearn()
    const t = setInterval(readAndLearn, 60000)
    return () => { cancelled = true; clearInterval(t) }
  }, [])

  /* ── URL-aware page setter ────────────────────────────────── */
  const setCurrentPage = useCallback((page) => {
    setCurrentPageState(page)
    setVisitedPages(prev => new Set([...prev, page]))
    const path = PAGE_TO_PATH[page] ?? '/dashboard'
    if (stripBase(window.location.pathname) !== path) {
      window.history.pushState({ page }, '', withBase(path))
    }
  }, [])

  /* ── Handle browser back / forward ───────────────────────── */
  useEffect(() => {
    const onPop = () => {
      const page = pageFromPath()
      setCurrentPageState(page)
      setVisitedPages(prev => new Set([...prev, page]))
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  /* ── Load installed language packs once at startup ────────── */
  // Sprachpakete lädt initLanguage() schon vor dem ersten Bild (main.jsx).

  /* ── First-run: open the setup wizard if nothing is configured ── */
  useEffect(() => {
    if (localStorage.getItem(SETUP_DONE_KEY)) return
    deviceService.listDevices()
      .then(r => {
        const hasDevice = (r.data ?? []).some(isFarmPrinter)
        if (hasDevice) {
          localStorage.setItem(SETUP_DONE_KEY, '1')  // existing install → never nag
        } else if (['/', '/dashboard'].includes(stripBase(window.location.pathname))) {
          setCurrentPage('setup')
        }
      })
      .catch(() => {})
  }, [setCurrentPage])

  /* ── Update check ─────────────────────────────────────────── */
  useEffect(() => {
    const checkUpdate = () =>
      systemService.getVersion()
        .then(r => setUpdateAvailable(r.data.update_available))
        .catch(() => {})
    checkUpdate()
    const t = setInterval(checkUpdate, 10 * 60 * 1000)
    return () => clearInterval(t)
  }, [])

  /* ── Auto-Reload nach Update ───────────────────────────────────
     Pollt die laufende Container-Version. Weicht sie vom geladenen Bundle ab,
     wurde aktualisiert (per Knopf ODER per CLI) → Seite neu laden, damit der
     offene Tab das neue Frontend bekommt. */
  useEffect(() => {
    let reloaded = false
    const check = () =>
      systemService.getRunningVersion()
        .then(r => {
          const v = r.data?.version
          if (!v || v === 'unknown') return
          if (v === VERSION) { clearVersionReloads(); setStuckVersion(null); return }
          // Nicht blind neu laden: bringt das Neuladen wieder dasselbe alte Bundle,
          // liefe das endlos (siehe reloadGuard). Nach zwei Versuchen wird es
          // gemeldet statt wiederholt.
          if (reloaded) return
          reloaded = true
          if (!reloadForVersionChange()) {
            reloaded = false
            setStuckVersion(v)
          }
        })
        .catch(() => {})
    check()
    const t = setInterval(check, 30000)
    const onVisible = () => { if (document.visibilityState === 'visible') check() }
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', onVisible)
    return () => {
      clearInterval(t)
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', onVisible)
    }
  }, [])

  /* ── Online / health check (local backend) ──────────────────
     Transiente Blips (Backend-Neustart nach Update) NICHT sofort rot zeigen: erst nach
     2 Fehlversuchen offline, und nach einem Fehler schneller nachfassen (4 s statt 30 s)
     → die Anzeige erholt sich in Sekunden statt erst beim nächsten regulären Poll. */
  useEffect(() => {
    let fails = 0, timer, busy = false
    const run = () => {
      busy = true
      clearTimeout(timer)
      healthService.check()
        .then(() => { fails = 0; setOnline(true); timer = setTimeout(run, 30000) })
        .catch(() => {
          fails += 1
          if (fails >= 2) { setOnline(false); setWasOffline(true) }
          timer = setTimeout(run, fails >= 2 ? 5000 : 2000)
        })
        .finally(() => { busy = false })
    }
    // Ein gescheiterter Abruf irgendwo: gleich nachsehen (nur solange alles gut schien).
    const onNetError = () => { if (!busy && fails === 0) run() }
    window.addEventListener('printloom:netError', onNetError)
    run()
    return () => { clearTimeout(timer); window.removeEventListener('printloom:netError', onNetError) }
  }, [])

  /* ── Multi-target health: printer · klipper ──────────────── */
  const fetchTargets = useCallback(() => {
    healthService.targets().then(r => setTargets(r.data)).catch(() => {})
  }, [])
  useEffect(() => {
    let timer
    const run = () => {
      healthService.targets()
        .then(r => { setTargets(r.data); timer = setTimeout(run, 30000) })
        // Bei einem Blip den LETZTEN Stand behalten (nicht auf Grau springen) + schnell nachfassen.
        .catch(() => { timer = setTimeout(run, 5000) })
    }
    run()
    // Status sofort auffrischen, wenn der Tab wieder sichtbar wird / Fokus bekommt —
    // sonst zeigt der Header nach längerem Wegklicken bis zu 30 s alten/keinen Stand.
    const onVisible = () => { if (document.visibilityState === 'visible') fetchTargets() }
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', fetchTargets)
    return () => {
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', fetchTargets)
    }
  }, [fetchTargets])
  // Bei jedem Seitenwechsel den Geräte-Status frisch holen (behebt „nach Seitenwechsel
  // kein Drucker angezeigt, erst nach Reload"): die SPA bleibt zwar montiert, aber ohne
  // Trigger lief der Status nur im 30-s-Takt.
  useEffect(() => { fetchTargets() }, [currentPage, fetchTargets])

  // Die Kopfzeile nennt die Seite nicht mehr (das tut die Überschrift der Seite,
  // Arbeitskopf) — der Browser-Tab schon.
  const currentTitle = tr(pageTitle(currentPage))
  // Eine Stelle für den Tab-Titel (services/tabTitle.js), mit Fortschritt der Farm.
  const titleFarm = farmTitleState(farmStatus)
  useEffect(() => {
    document.title = tabTitle(currentTitle, titleFarm)
  }, [currentTitle, titleFarm.running, titleFarm.progress, titleFarm.fileName]) // eslint-disable-line react-hooks/exhaustive-deps

  /* ── Render a page — lazy mount, never unmount ────────────── */
  // Components are only created on first visit, then kept in the DOM
  // (but hidden via CSS) so their state survives page switches. Der
  // PageActiveContext sagt der Seite, ob sie gerade sichtbar ist — versteckte
  // Seiten pausieren ihr Polling (usePageActive/useAutoRefresh).
  // Seiten mit eigenen Props; alle anderen bekommen keine.
  const pageProps = {
    autofarm: { setCurrentPage, todo, publishRack },
    rack:     { setCurrentPage },
    configuration: { setCurrentPage },
    dashboard: { setCurrentPage },
    drucker:  { setCurrentPage },
    kalibrierung: { setCurrentPage },
    library:  { setCurrentPage },
    system:   { onUpdateAvailable: setUpdateAvailable, onUpdatePhase: setUpdateOverlay, setCurrentPage },
    setup:    { setCurrentPage },
  }
  const page = (id, Component, extraProps = {}) => {
    if (!visitedPages.has(id)) return null
    return (
      <div key={id} hidden={currentPage !== id}>
        <PageActiveContext.Provider value={currentPage === id}>
          <ErrorBoundary>
            <Suspense fallback={<PageFallback />}>
              <Component {...extraProps} />
            </Suspense>
          </ErrorBoundary>
        </PageActiveContext.Provider>
      </div>
    )
  }

  return (
    <div className="h-screen [height:100dvh] overflow-hidden bg-frame flex flex-col">

      {/* Kopf auf dem Rahmen: links Name mit Version, rechts Notaus und Zustände. */}
      <header className="h-[58px] flex items-center gap-2 sm:gap-3 px-3 sm:pr-5 flex-shrink-0 z-header pt-[env(safe-area-inset-top)] box-content">
        <button onClick={toggleNav} className="btn btn-ghost btn-sm rail:hidden" aria-expanded={navOpenMobile}>
          {tr('Menü')}
        </button>
        <button onClick={() => setCurrentPage('dashboard')} className="flex items-baseline gap-2 shrink-0 mr-1 min-h-[44px] pl-1">
          <span className="font-display text-xl sm:text-2xl font-semibold text-ink">Printloom</span>
          <span className="hidden sm:inline text-[13px] text-sub">v{VERSION}</span>
        </button>

        <div className="ml-auto flex items-center gap-2 min-w-0">
          {/* Notaus auf jeder Seite, auch in der schmalen Ansicht. */}
          <EmergencyStop compact />
          {startCountdown > 0 && (
            <div title={tr('Nächster Job startet automatisch')} className="pill border-blue-700 bg-blue-900 text-blue-300">
              <Icon name="hourglass" />
              <span className="tabular-nums">{tr('Start in {0}s', startCountdown)}</span>
            </div>
          )}
          {/* Smart-Steckdose (Konfiguration → Geräte → Energie & Kosten). Ohne
              eingerichtete Steckdose rendert die Komponente nichts. */}
          <PowerToggle farmRunning={!!farmStatus?.running} />
          <StatusPill label={tr('Drucker')} target={online === false ? { status: 'offline', detail: tr('Backend offline') } : targets?.printer} />
          {/* Der Arm. Hieß bis v1.1.88 „Klipper" — mit einem U1 (auch Klipper) las man
              das als Zustand des Druckers. */}
          <StatusPill label="OTTOeject" target={online === false ? { status: 'offline', detail: tr('Backend offline') } : targets?.klipper} />
          <span className="hidden quer:inline text-[13px] text-sub tabular-nums select-none px-1" title={tr('Uhrzeit')}>
            {clock.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </span>
          <ThemeToggle />
        </div>
      </header>

      {/* Der Server läuft auf einer anderen Version als dieser Tab, und Neuladen
          hat daran nichts geändert — dann liegt das alte Frontend im Browser-Cache.
          Lieber einmal klar sagen, was zu tun ist, als endlos weiter neu zu laden. */}
      {/* Unlesbare Datendatei (seit v1.1.48): Printloom ersetzt sie nicht mehr still
          durch die Vorgabe — also muss man davon erfahren, auf jeder Seite. */}
      {brokenFiles.length > 0 && (
        <div className="bg-red-950 border-b border-red-700 px-5 py-2 flex flex-wrap items-center gap-3 flex-shrink-0" role="alert">
          <span className="text-red-400 text-sm">⚠</span>
          <p className="text-red-200 text-[13px] flex-1">
            {tr('Datendatei unlesbar: {0}. Printloom hat nichts überschrieben und die Farm startet nicht, bis das geklärt ist.', brokenFiles.join(', '))}
          </p>
          <button onClick={() => setCurrentPage('system')} className="btn btn-danger btn-sm text-xs">
            {tr('Zum Datenspeicher')}
          </button>
        </div>
      )}

      {/* Ohne Server sind Listen leer oder veraltet — das muss auf jeder Seite stehen,
          sonst liest sich „Noch kein Gerät angelegt" wie ein echter Stand. */}
      {(online === false || wasOffline) && !updateOverlay && (
        <div role="status" className="bg-amber-900 border-b border-amber-700 px-5 py-2 flex flex-wrap items-center gap-3 flex-shrink-0">
          <p className="text-amber-200 text-[13px] flex-1 min-w-0">
            {online === false
              ? tr('Printloom-Server nicht erreichbar — Anzeigen können leer oder veraltet sein. Es wird laufend neu versucht.')
              : tr('Verbindung zum Printloom-Server ist wieder da. Neu laden, damit alle Listen stimmen — nicht gespeicherte Eingaben vorher sichern.')}
          </p>
          {online !== false && (<>
            <button type="button" onClick={() => window.location.reload()} className="btn btn-secondary btn-sm">{tr('Neu laden')}</button>
            <button type="button" onClick={() => setWasOffline(false)} className="btn btn-ghost btn-sm">{tr('Schließen')}</button>
          </>)}
        </div>
      )}

      <ArmOwnerBanner onOpenRack={() => setCurrentPage('rack')} />

      {stuckVersion && (
        <div className="bg-amber-900 border-b border-amber-700 px-5 py-2 flex items-center gap-3 flex-shrink-0">
          <span className="text-amber-400 text-sm">⚠</span>
          <p className="text-amber-200 text-[13px] flex-1">
            {tr('Der Server läuft auf v{0}, dieser Tab zeigt noch v{1}. Neu laden hat nicht geholfen — der Browser hält die alte Fassung fest.', stuckVersion, VERSION)}
            {' '}
            <span className="font-mono bg-amber-800 px-1 rounded">Strg</span>+
            <span className="font-mono bg-amber-800 px-1 rounded">Umschalt</span>+
            <span className="font-mono bg-amber-800 px-1 rounded">R</span>
            {' '}{tr('lädt unter Umgehung des Caches.')}
          </p>
          <button onClick={() => { clearVersionReloads(); window.location.reload(true) }}
            className="btn-secondary text-xs flex-shrink-0">{tr('Nochmal versuchen')}</button>
        </div>
      )}

      <div className="flex flex-1 overflow-hidden">
        <Navigation
          currentPage={currentPage}
          setCurrentPage={setCurrentPage}
          updateAvailable={updateAvailable}
          todoCount={todo.count}
          collapsed={navCollapsed}
          onToggleCollapsed={toggleNav}
          mobileOpen={navOpenMobile}
          onCloseMobile={() => setNavOpenMobile(false)}
        />

        {/* Das Papier: eine Fläche auf dem Rahmen, ohne Schatten. */}
        <main className="flex-1 min-w-0 overflow-auto bg-paper border-t border-l border-rule rail:rounded-tl-lg">
          {/* Eine Breitenregel für alle Seiten (seit v1.1.69): volle Breite bis 1600 px.
              Ausnahme Auto Farm: Ihr Raster nutzt auch 21:9 ganz aus. */}
          <div className={`px-3 py-4 sm:px-6 sm:pt-5 pb-[calc(3.5rem+env(safe-area-inset-bottom))] ${
            currentPage === 'autofarm' ? '' : 'max-w-[1600px]'}`}>
{PAGES.map(p => page(p.id, PAGE_COMPONENTS[p.id], pageProps[p.id]))}
            {/* „Entnommen“ gibt es am Regal und auf der Fehlerkarte: Das Rückgängig steht deshalb
                hier, einmal für jede Seite. */}
            <TakenUndoList />
          </div>
        </main>
      </div>
      {/* Full-screen update overlay — blocks all interaction */}
      {updateOverlay && (
        <div className="fixed inset-0 z-blocker bg-surface-950/95 flex flex-col items-center justify-center gap-6 select-none">
          {updateOverlay === 'running' ? (
            <>
              <div className="w-12 h-12 rounded-full border-[3px] border-surface-700 border-t-blue-600 animate-spin" />
              <div className="text-center space-y-2">
                <p className="text-lg font-semibold text-surface-100">{tr('Update läuft…')}</p>
                <p className="text-sm text-surface-400">{tr('Container wird neugestartet — bitte warten')}</p>
                <p className="text-sm text-blue-400 mt-1">{tr('Die Seite lädt sich nach Fertigstellung automatisch neu')}</p>
                <p className="text-xs text-surface-600 mt-3">{tr('Keine Eingaben möglich während des Updates')}</p>
              </div>
            </>
          ) : (
            <>
              <div className="w-12 h-12 rounded-full bg-emerald-900 border-2 border-emerald-600 flex items-center justify-center">
                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="text-emerald-400">
                  <polyline points="20 6 9 17 4 12"/>
                </svg>
              </div>
              <div className="text-center space-y-2">
                <p className="text-lg font-semibold text-emerald-400">{tr('Update abgeschlossen')}</p>
                <p className="text-sm text-surface-400">{tr('Seite wird neu geladen…')}</p>
              </div>
            </>
          )}
        </div>
      )}
      <ChoiceHost />
      <Toaster />
      <WhatsNew />
    </div>
  )
}

export default App
