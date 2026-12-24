import React from 'react'
import { useLanguage } from '../services/i18n'
import { trFarmText } from '../services/faultHelp'
import Icon from './Icon'

/* Zurückgestellter Job in der Warteschlange: Wort, Symbol und Grund. */
export default function DeferredBadge({ deferred }) {
  const { tr } = useLanguage()
  if (!deferred) return null
  return (
    <p className="text-[12px] text-amber-300 break-words">
      <Icon name="forward" size={12} /> {tr('Zurückgestellt')}: {trFarmText(deferred.reason)}
    </p>
  )
}
