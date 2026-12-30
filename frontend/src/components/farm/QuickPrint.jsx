/* „+ Druck“ direkt in der Warteschlange: Datei wählen oder hineinziehen, fertig eingereiht.
   Läuft die Farm (oder hat der Druck ein „!“/„?“), bleibt er stehen, bis man ihn mit einer
   Halten-Taste bestätigt — ein versehentlich fallen gelassener Druck startet so nicht. */
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { autofarmService, fileService } from '../../services/api'
import { apiError } from '../../services/apiError'
import { useLanguage } from '../../services/i18n'
import { crashState, enqueueOnce, farmState, plateCount, printable, recentPrints } from '../../services/quickPrint'
import { jobTitle } from '../../services/startPreview'
import { pushToast } from '../../services/toast'
import { useAutoRefresh, usePageActive } from '../../services/useAutoRefresh'
import HoldButton from '../HoldButton'

const api = { ...autofarmService, crashCheck: fileService.crashCheck, getQuickMeta: fileService.getQuickMeta }
const hasFiles = (e) => Array.from(e.dataTransfer?.types ?? []).includes('Files')

export default function QuickPrint({ running }) {
  const { tr } = useLanguage()
  const active = usePageActive()
  const [recent, setRecent] = useState([])
  const [items, setItems] = useState([])
  const [drag, setDrag] = useState(false)
  const input = useRef(null)
  const busy = useRef(new Set())      // gegen Doppelklick, bevor die Anzeige nachkommt

  const load = useCallback(() => Promise.all([autofarmService.getCompleted(100), fileService.listFiles(0, 2000)])
    .then(([h, f]) => setRecent(recentPrints(h.data?.items, f.data?.files ?? [])))
    .catch(e => console.warn('Zuletzt gedruckt nicht geladen:', e?.message || e)), [])
  useAutoRefresh(load, 0)

  const put = (key, patch) => setItems(list => list.some(i => i.key === key)
    ? list.map(i => (i.key === key ? { ...i, ...patch } : i)) : [...list, { key, ...patch }])
  const drop = (key) => { busy.current.delete(key); setItems(list => list.filter(i => i.key !== key)) }

  const enqueue = async (item) => {
    put(item.key, { ...item, phase: 'adding' })
    const res = await enqueueOnce(api, item)
    window.dispatchEvent(new CustomEvent('printloom:queueChanged'))
    if (res.state === 'added') {
      drop(item.key)
      pushToast(tr('„{0}“ steht in der Warteschlange', jobTitle(item)), 'success')
    } else {
      put(item.key, { phase: res.state, before: res.before, message: res.error ? apiError(res.error) : '' })
    }
  }

  // Ab „Datei liegt in der Bibliothek“: prüfen, dann sofort einreihen oder nachfragen. Auch
  // „Erneut versuchen“ geht hier durch: Die Farm kann inzwischen laufen.
  const offer = async (item) => {
    put(item.key, { ...item, phase: 'checking' })
    const crash = await crashState(api, item.fileId, item.plate)
    const plates = await plateCount(api, item)
    const farm = await farmState(api)
    if (crash === 'ok' && farm === 'off' && plates === 1) return enqueue(item)
    put(item.key, { phase: 'confirm', crash, farm, plates })
  }

  const addFile = async (file) => {
    const key = `up:${file.name}:${file.size}:${file.lastModified}`
    if (busy.current.has(key)) return
    busy.current.add(key)
    const item = { key, fileName: file.name, plate: null }
    if (!printable(file.name)) return put(key, { ...item, phase: 'rejected', message: tr('Nur .3mf / .gcode können in die Queue') })
    put(key, { ...item, phase: 'upload' })
    let fileId
    try {
      const form = new FormData()
      form.append('file', file)
      fileId = (await fileService.uploadFile(form)).data.id
    } catch (e) {
      busy.current.delete(key)          // dieselbe Datei darf gleich noch einmal
      return put(key, { phase: 'rejected', message: tr('Hochladen fehlgeschlagen: {0}', apiError(e)) })
    }
    await offer({ ...item, fileId })
    load()
  }
  const addFiles = async (list) => { for (const file of Array.from(list ?? [])) await addFile(file) }

  const addRecent = async (r) => {
    if (busy.current.has(r.key)) return
    busy.current.add(r.key)
    await offer(r)
  }


  // Ablagefläche zeigen, sobald Dateien über die Seite gezogen werden. Daneben Fallengelassenes
  // darf der Browser nicht öffnen.
  const addRef = useRef(addFiles)
  addRef.current = addFiles
  useEffect(() => {
    if (!active) return undefined
    let timer
    const over = (e) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      setDrag(true)
      clearTimeout(timer)
      timer = setTimeout(() => setDrag(false), 200)    // dragover kommt laufend, solange gezogen wird
    }
    const dropped = (e) => {
      if (!hasFiles(e)) return
      e.preventDefault()
      setDrag(false)
    }
    window.addEventListener('dragover', over)
    window.addEventListener('drop', dropped)
    return () => {
      clearTimeout(timer)
      window.removeEventListener('dragover', over)
      window.removeEventListener('drop', dropped)
    }
  }, [active])

  const hint = running
    ? tr('Die Farm läuft: Eingereihtes druckt sie ohne weiteren Klick. Darum erst mit „Einreihen“ bestätigen.')
    : tr('Die Datei kommt in die Bibliothek und in die Warteschlange. Gedruckt wird erst, wenn die Farm läuft.')

  return (
    <div className="mb-3 space-y-2">
      <div
        onDrop={(e) => { if (hasFiles(e)) { e.preventDefault(); e.stopPropagation(); setDrag(false); addRef.current(e.dataTransfer.files) } }}
        className={`rounded-xl border-2 border-dashed transition-colors ${
          drag ? 'border-blue-500 bg-blue-950/30 p-8' : 'border-surface-700 p-2.5'}`}>
        <div className="flex items-center gap-2.5 flex-wrap">
          <button type="button" className="btn btn-primary" onClick={() => input.current?.click()}>
            {tr('+ Druck')}
          </button>
          <p className="text-[11px] text-surface-400 flex-1 min-w-[12rem]" aria-live="polite">
            {drag ? <span className="text-sm font-medium text-blue-300">{tr('Hier ablegen')} · </span> : null}{hint}
          </p>
        </div>
        <input ref={input} type="file" accept=".3mf,.gcode" multiple className="hidden"
          onChange={(e) => { addFiles(Array.from(e.target.files)); e.target.value = '' }} />
      </div>

      {recent.length > 0 && (
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-[11px] text-surface-500">{tr('Zuletzt gedruckt')}</span>
          {recent.map(r => (
            <button key={r.key} type="button" className="btn btn-ghost btn-sm text-xs max-w-[16rem]"
              onClick={() => addRecent(r)} title={jobTitle(r)}
              aria-label={tr('„{0}“ noch einmal einreihen', jobTitle(r))}>
              <span className="truncate">+ {jobTitle(r)}</span>
            </button>
          ))}
        </div>
      )}

      {items.map(item => (
        <div key={item.key} role="status" className={`rounded-lg border px-3 py-2 space-y-1 ${
          ['confirm', 'upload', 'checking', 'adding'].includes(item.phase)
            ? 'border-blue-800/60 bg-blue-950/20' : 'border-red-900/70 bg-red-950/20'}`}>
          <p className="text-xs font-medium text-surface-200 break-all">{jobTitle(item)}</p>
          {['upload', 'checking', 'adding'].includes(item.phase) && (
            <p className="text-[11px] text-surface-400 animate-pulse">
              {item.phase === 'upload' ? tr('Wird hochgeladen…') : item.phase === 'adding' ? tr('Wird eingereiht…') : tr('Wird geprüft…')}
            </p>
          )}
          {item.phase === 'confirm' && (
            <>
              {item.plates > 1 && <p className="text-[11px] text-surface-200">{tr('Die Datei hat {0} Platten: Alle kommen in die Warteschlange.', item.plates)}</p>}
              {item.plates === null && <p className="text-[11px] text-amber-300">{tr('Zahl der Platten unbekannt: Alle Platten der Datei kommen in die Warteschlange.')}</p>}
              {item.crash === 'risk' && <p className="text-[11px] text-red-300">{tr('! Der Druck kann mit dem OTTOeject-Arm zusammenstoßen (Details in der Datei-Bibliothek).')}</p>}
              {item.crash === 'unknown' && <p className="text-[11px] text-amber-300">{tr('? Kollision mit dem Arm nicht geprüft.')}</p>}
              {item.farm !== 'off' && <p className="text-[11px] text-amber-300">{item.farm === 'running'
                ? tr('Die Farm läuft und druckt diese Datei ohne weiteren Klick.')
                : tr('Ob die Farm läuft, ist unbekannt. Läuft sie, druckt sie diese Datei ohne weiteren Klick.')}</p>}
            </>
          )}
          {item.phase === 'failed' && <p className="text-[11px] text-red-300">{tr('Liegt in der Bibliothek, aber nicht in der Warteschlange: {0}', item.message)}</p>}
          {item.phase === 'unknown' && <p className="text-[11px] text-red-300">{tr('Unklar, ob eingereiht wurde: bitte in der Warteschlange nachsehen. „Erneut versuchen“ sieht zuerst nach und reiht nie doppelt ein.')}</p>}
          {item.phase === 'rejected' && <p className="text-[11px] text-red-300">{item.message}</p>}
          <div className="flex gap-2 flex-wrap">
            {item.phase === 'confirm' && (
              <HoldButton onConfirm={() => enqueue(item)} targetKey={item.key} className="btn btn-primary btn-sm"
                hint={tr('„{0}“ kommt in die Warteschlange.', jobTitle(item))}>{tr('Einreihen')}</HoldButton>
            )}
            {['failed', 'unknown'].includes(item.phase) && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => offer(item)}>{tr('Erneut versuchen')}</button>
            )}
            {['confirm', 'failed', 'unknown', 'rejected'].includes(item.phase) && (
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => drop(item.key)}>
                {item.phase === 'confirm' ? tr('Nicht einreihen') : tr('Schließen')}
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
