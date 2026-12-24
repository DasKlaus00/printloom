import React, { useState, useEffect } from 'react'
import { VERSION } from '../version'
import Sheet from './Sheet'
import { useLanguage } from '../services/i18n'

/* „Was ist neu" beim ersten Start nach einem Update (Phase 2.6).

   Der Changelog stand bisher nur auf der System-Seite — wer nicht dorthin ging,
   erfuhr nie, was sich geändert hat. Hier kommt er einmal von selbst, und zwar
   NUR nach einem echten Versionswechsel:

   - Erststart (nichts gespeichert) zeigt NICHTS. Sonst begrüßt eine
     Neuinstallation den Nutzer mit einer Änderungsliste zu Dingen, die er nie
     gesehen hat — die merkt sich einfach die aktuelle Version.
   - Danach erscheint das Fenster genau dann, wenn die gespeicherte Version von
     der laufenden abweicht, und zeigt alle Einträge dazwischen. */

const SEEN_KEY = 'printloom_seen_version'

function cmp(a, b) {
  const pa = String(a).split('.').map(Number), pb = String(b).split('.').map(Number)
  for (let i = 0; i < 3; i++) {
    if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0)
  }
  return 0
}

export default function WhatsNew() {
  const { tr, lang } = useLanguage()
  const [entries, setEntries] = useState(null)

  useEffect(() => {
    let seen
    try { seen = localStorage.getItem(SEEN_KEY) } catch { return }
    if (!seen) {
      // Erststart: nur merken, nichts zeigen.
      try { localStorage.setItem(SEEN_KEY, VERSION) } catch { /* Privatmodus */ }
      return
    }
    if (seen === VERSION) return
    // Den Changelog (über 200 kB) erst laden, wenn es wirklich etwas zu zeigen gibt —
    // bis v1.1.76 steckte er in jedem Start-Bundle.
    let alive = true
    import('../changelog').then(({ CHANGELOG }) => {
      if (!alive) return
      const list = CHANGELOG.filter(e => cmp(e.version, seen) > 0 && cmp(e.version, VERSION) <= 0)
      if (list.length) setEntries(list.slice(0, 5))
      else { try { localStorage.setItem(SEEN_KEY, VERSION) } catch { /* egal */ } }
    }).catch(e => console.warn('Changelog nicht geladen:', e?.message || e))
    return () => { alive = false }
  }, [])

  if (!entries) return null

  const close = () => {
    try { localStorage.setItem(SEEN_KEY, VERSION) } catch { /* egal */ }
    setEntries(null)
  }

  return (
    <Sheet title={tr('Was ist neu')} onClose={close}
      footer={<button onClick={close} className="btn btn-primary" data-autofocus>{tr('Verstanden')}</button>}>
      <p className="text-sm text-sub mb-3">{tr('Aktualisiert auf Version {0}', VERSION)}</p>
      <div className="space-y-4">
        {entries.map(e => (
          <div key={e.version} className="space-y-1.5">
            <p className="text-sm font-mono font-semibold">v{e.version}</p>
            <ul className="space-y-1 list-disc pl-5">
              {((lang === 'de' ? e.de : e.en) ?? e.de ?? []).map((line, i) => (
                <li key={i} className="text-sm leading-relaxed">{line}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Sheet>
  )
}
