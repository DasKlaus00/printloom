/* Bild aus dem Druckraum. Blendet sich aus, wenn es keines (mehr) gibt. */
import React, { useEffect, useState } from 'react'
import { withBase } from '../services/basePath'
import { useLanguage } from '../services/i18n'

export default function Snapshot({ name, alt, className = 'h-16' }) {
  const { tr } = useLanguage()
  const [gone, setGone] = useState(false)
  useEffect(() => { setGone(false) }, [name])
  if (!name || gone) return null
  const src = withBase(`/api/printer/snapshots/${name}`)
  return (
    <a href={src} target="_blank" rel="noreferrer" className="block w-fit" title={tr('Bild groß öffnen')}>
      <img src={src} alt={alt || tr('Bild aus dem Druckraum')} loading="lazy" onError={() => setGone(true)}
        className={`${className} rounded border border-surface-700 object-cover`} />
    </a>
  )
}
