/* Arbeitskopf aller Seiten: Titel links, Werkzeuge rechts, darunter die 2-px-Regel
   (Design 06). EINE Stelle für Größe und Stil der Überschrift.
   Titel immer als fertiges tr('…') übergeben — sonst sieht der i18n-Test sie nicht. */
import React from 'react'

export function PageTitle({ children, className = '' }) {
  return <h1 className={`font-display text-[2rem] sm:text-[2.3rem] font-semibold text-ink leading-[1.05] ${className}`}>{children}</h1>
}

export default function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex items-end justify-between gap-x-4 gap-y-2 flex-wrap border-b-2 border-rule pb-3">
      <div className="min-w-0">
        <PageTitle>{title}</PageTitle>
        {subtitle && <p className="text-sm text-sub mt-1">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 flex-wrap">{actions}</div>}
    </div>
  )
}
