import { useCallback, useState } from 'react'
import { useLanguage } from '../services/i18n'
import { controlService } from '../services/api'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { pushToast } from '../services/toast'
import HoldButton from './HoldButton'

/* Nur EIN Printloom steuert den Arm. Steuert ihn ein anderes, steht das auf jeder Seite —
   sonst lehnt jede Taste ab, ohne dass man weiß, warum. Fragt nur bei sichtbarem Tab. */
export default function ArmOwnerBanner() {
  const { tr } = useLanguage()
  const [owner, setOwner] = useState(null)
  const load = useCallback(() => {
    controlService.armOwner()
      .then(r => setOwner(r.data))
      // Den letzten Stand behalten: Den Ausfall des Servers meldet die Kopfzeile selbst.
      .catch(e => console.warn('Arm-Besitzer nicht gelesen:', e?.message || e))
  }, [])
  useAutoRefresh(load, 5000)

  if (!owner?.foreign) return null
  const since = owner.since ? new Date(owner.since) : null

  const takeOver = async () => {
    const r = await controlService.takeOverArm()
    pushToast(r.data?.check_gripper
      ? tr('Arm übernommen. Greifer und Drucker prüfen und im Hinweis bestätigen.')
      : tr('Arm übernommen.'), 'success')
    load()
  }

  return (
    <div role="alert" className="bg-amber-900 border-b border-amber-700 px-5 py-2 flex flex-wrap items-center gap-3 flex-shrink-0">
      <div className="text-amber-200 text-[13px] flex-1 min-w-0">
        <p>
          {owner.state === 'unreadable'
            ? tr('Wer den Arm steuert, ist nicht lesbar. Es fährt nichts — erst den Arm übernehmen.')
            : tr('Ein anderes Printloom ({0}) steuert den Arm. Hier ist nur Zusehen möglich.', owner.name || '?')}
          {since && !Number.isNaN(since.getTime()) && <> {tr('Seit {0}.', since.toLocaleString())}</>}
        </p>
        {owner.farm_running && (
          <p className="font-semibold">{tr('Dort läuft die Farm. Nach dem Übernehmen hält sie an.')}</p>
        )}
      </div>
      <HoldButton onConfirm={takeOver} targetKey={`${owner.name}|${owner.since}`}
        hint={tr('Danach darf nur dieses Printloom den Arm bewegen. Vorher nachsehen: Der Arm steht still.')}>
        {tr('Arm hier übernehmen')}
      </HoldButton>
    </div>
  )
}
