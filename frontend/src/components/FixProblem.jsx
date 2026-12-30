/* Eine rote Meldung samt Lösung: welcher Wert, um wie viel. Die ganze Karte ist die Taste
   zur Stelle. Die Zahlen rechnet das Backend nach (services/geometry_fix.py), hier wird
   nichts gerechnet und nichts geändert. */
import React from 'react'
import { useLanguage, trProblem } from '../services/i18n'

const num = (v) => Math.round(v * 100) / 100

export default function FixProblem({ problem, onJump }) {
  const { tr } = useLanguage()
  const fix = problem.fix
  const box = 'block w-full text-left text-[13px] rounded border px-3 py-2 min-h-[44px] border-red-700 bg-red-950 text-red-300'
  if (!fix) return <p className={box}>{trProblem(problem)}</p>
  const line = (s) => tr(s.delta < 0 ? '{0}: um {1} mm kleiner machen (jetzt {2}, neu {3})' : '{0}: um {1} mm größer machen (jetzt {2}, neu {3})',
    trProblem(s.what), num(Math.abs(s.delta)), num(s.value), num(s.new))
  const content = (
    <>
      <span className="block">{trProblem(problem)}</span>
      {fix.first && <span className="block mt-1 font-semibold">{line(fix.first)}</span>}
      {fix.more?.map(s => <span key={s.id} className="block">{tr('Oder: {0}', line(s))}</span>)}
      {fix.note && <span className="block mt-1 font-semibold">{trProblem(fix.note)}</span>}
      {fix.hints?.map(h => <span key={h.code} className="block text-[12px]">{trProblem(h)}</span>)}
    </>
  )
  if (!onJump || !fix.target) return <div className={box}>{content}</div>
  return (
    <button type="button" className={`${box} hover:border-red-600`} onClick={() => onJump(problem)}>
      {content}
      <span className="block mt-1 underline">{tr('Zur Stelle springen →')}</span>
    </button>
  )
}
