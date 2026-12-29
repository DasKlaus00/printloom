/* System → „Als App installieren“: Knopf, wenn der Browser es anbietet, sonst der Weg
   von Hand. Ehrlich bleiben: über HTTP im Heimnetz geht nicht alles. */
import React, { useEffect, useState } from 'react'
import { useLanguage } from '../services/i18n'
import { installState, promptInstall, subscribeInstall } from '../services/pwa'
import { apiError } from '../services/apiError'
import { pushToast } from '../services/toast'

export default function InstallApp() {
  const { tr } = useLanguage()
  const [state, setState] = useState(installState)
  useEffect(() => {
    const sync = () => setState(installState())
    sync()
    return subscribeInstall(sync)
  }, [])

  const install = async () => {
    try { await promptInstall() } catch (e) { pushToast(apiError(e, tr('Installation nicht möglich')), 'error') }
  }

  const steps = {
    ios: [tr('Diese Seite in Safari öffnen.'), tr('Auf „Teilen“ tippen, dann „Zum Home-Bildschirm“.'), tr('Printloom danach über das neue Symbol öffnen.')],
    android: [tr('Das Menü des Browsers öffnen.'), tr('„App installieren“ oder „Zum Startbildschirm hinzufügen“ wählen.')],
    chromium: [tr('In Edge: Menü „…“ → Apps → „Diese Website als App installieren“.'), tr('In Chrome: Menü „⋮“ → „Streamen, speichern und teilen“ → „Seite als App installieren“.'), tr('Unter Windows danach das Symbol in der Taskleiste mit der rechten Maustaste anklicken → „An Taskleiste anheften“.')],
    safari: [tr('In Safari: Menü „Ablage“ → „Zum Dock hinzufügen“.')],
    other: [tr('Dieser Browser bietet vermutlich keine Installation an. Mit Edge, Chrome oder auf dem iPad mit Safari geht es.')],
  }[state.platform]

  return (
    <div className="card space-y-2">
      <h2 className="section-label mb-0">{tr('Als App installieren')}</h2>
      {state.standalone ? (
        <p className="text-sm text-ink" role="status">{tr('Printloom läuft gerade als App.')}</p>
      ) : (
        <>
          <p className="text-xs text-surface-400">{tr('Eigenes Fenster mit Symbol auf dem Home-Bildschirm oder in der Taskleiste. Die Daten bleiben auf deinem Printloom-Server; ohne Verbindung zeigt die App nichts an.')}</p>
          {state.installed && <p className="text-sm text-ink" role="status">{tr('Installiert. Du findest Printloom jetzt bei deinen Apps.')}</p>}
          {state.canPrompt ? (
            <button type="button" className="btn btn-primary" onClick={install}>{tr('Printloom installieren')}</button>
          ) : !state.installed && (
            <ol className="list-decimal list-inside text-sm text-ink space-y-1">
              {steps.map(s => <li key={s}>{s}</li>)}
            </ol>
          )}
          {!state.secure && (
            <p className="text-xs text-amber-400">{tr('Du nutzt Printloom über HTTP im Heimnetz. Das Symbol auf dem iPad geht trotzdem. Push-Meldungen und der Installationsknopf in Chrome und Edge gehen so nicht; ausgenommen ist http://127.0.0.1 auf dem Rechner, auf dem Printloom läuft.')}</p>
          )}
        </>
      )}
    </div>
  )
}
