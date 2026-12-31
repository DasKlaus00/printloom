import { useCallback, useSyncExternalStore } from 'react'
import { useLanguage } from '../services/i18n'
import { controlService } from '../services/api'
import { armOwner, setArmOwner, subscribeArmOwner } from '../services/armOwner'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { pushToast } from '../services/toast'
import HoldButton from './HoldButton'

/* Nur EIN Printloom steuert den Arm. Steuert ihn ein anderes, steht das auf jeder Seite —
   sonst lehnt jede Taste ab, ohne dass man weiß, warum. Fragt nur bei sichtbarem Tab. */
export default function ArmOwnerBanner({ onOpenRack }) {
  const { tr } = useLanguage()
  const owner = useSyncExternalStore(subscribeArmOwner, armOwner, armOwner)
  const load = useCallback(() => {
    controlService.armOwner()
      .then(r => setArmOwner(r.data))
      // Den letzten Stand behalten: Den Ausfall des Servers meldet die Kopfzeile selbst.
      .catch(e => console.warn('Arm-Besitzer nicht gelesen:', e?.message || e))
  }, [])
  useAutoRefresh(load, 5000)

  if (owner?.check && !owner.foreign) {
    const confirm = async () => {
      await controlService.confirmArmCheck()
      pushToast(tr('Bestätigt.'), 'success')
      load()
    }
    return (
      <div role="alert" className="bg-amber-900 border-b border-amber-700 px-5 py-2 flex flex-wrap items-center gap-3 flex-shrink-0">
        <p className="text-amber-200 text-[13px] w-full sm:w-auto sm:flex-1 min-w-0">
          {tr('Ein anderes Printloom hat den Arm bewegt. Ist der Greifer leer, und stimmen Druckbett und Regal mit den Einträgen? Bis zur Bestätigung fährt von hier nichts.')}
        </p>
        <button type="button" onClick={onOpenRack} className="btn btn-secondary btn-sm">{tr('Zum Regal')}</button>
        <HoldButton onConfirm={confirm} targetKey="arm-check">{tr('Greifer leer, Bett und Regal stimmen')}</HoldButton>
      </div>
    )
  }
  if (!owner?.foreign) return null
  const since = owner.since ? new Date(owner.since) : null

  const takeOver = async () => {
    const r = await controlService.takeOverArm()
    pushToast(r.data?.check_gripper
      ? tr('Arm übernommen. Greifer, Druckbett und Regal prüfen und oben bestätigen.')
      : tr('Arm übernommen.'), 'success')
    load()
  }

  return (
    <div role="alert" className="bg-amber-900 border-b border-amber-700 px-5 py-2 flex flex-wrap items-center gap-3 flex-shrink-0">
      <div className="text-amber-200 text-[13px] w-full sm:w-auto sm:flex-1 min-w-0">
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
        hint={tr('Danach darf nur dieses Printloom den Arm bewegen. Das gilt erst, wenn beide Printloom diese Version haben. Vorher nachsehen: Der Arm steht still.')}>
        {tr('Arm hier übernehmen')}
      </HoldButton>
    </div>
  )
}
