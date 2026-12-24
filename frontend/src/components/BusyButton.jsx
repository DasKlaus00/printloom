/* Taste, die ihren laufenden Vorgang selbst zeigt (Design 06, M10). Solange `busy`
   gilt, ist ein zweiter Start gesperrt und die Größe bleibt. `progress` (0…1) nur mit
   bestätigten Einheiten füllen; ohne ihn läuft ein Balken ohne Prozentangabe. */
import React from 'react'

export default function BusyButton({ busy, progress, busyLabel, className = 'btn btn-primary', children, disabled, ...rest }) {
  const known = Number.isFinite(progress)
  return (
    <button type="button" {...rest} disabled={disabled || busy} aria-busy={busy || undefined}
      className={`relative overflow-hidden ${className}`}>
      <span className="relative inline-grid place-items-center">
        <span className={`inline-flex items-center gap-2 [grid-area:1/1] ${busy ? 'invisible' : ''}`}>{children}</span>
        {busy && <span className="[grid-area:1/1] whitespace-nowrap" role="status">{busyLabel || children}</span>}
      </span>
      {busy && (
        <span className={`busy-bar ${known ? '' : 'unknown'}`} aria-hidden="true">
          <span style={known ? { transform: `scaleX(${Math.max(0, Math.min(1, progress))})` } : undefined} />
        </span>
      )}
    </button>
  )
}
