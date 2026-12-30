import { useState, useEffect, useCallback } from 'react'
import { pushToast } from '../services/toast'
import ColorDot from '../components/ColorDot'
import PageHeader from '../components/PageHeader'
import { filamentService, deviceService, printerService } from '../services/api'
import { learnFromAms } from '../services/amsLearn'
import { useAutoRefresh } from '../services/useAutoRefresh'
import { useLanguage } from '../services/i18n'
import HoldButton from '../components/HoldButton'
import BusyButton from '../components/BusyButton'

const MATERIALS = [
  'Alle', 'PLA Basic', 'PLA Matte', 'PLA Silk', 'PLA Sparkle', 'PLA Marble',
  'PETG Basic', 'PETG HF', 'ABS', 'ASA', 'TPU 95A HF', 'TPU 90A',
  'PA6-CF', 'PA-CF', 'PPA-CF', 'PPA-GF', 'PC', 'Support W', 'Support PLA', 'HIPS', 'PVA',
]

function ColorSwatch({ hex, size = 'md' }) {
  return <ColorDot hex={hex} size={size === 'sm' ? 'w-4 h-4' : 'w-6 h-6'} />
}

function FilamentCard({ f, isCustom, onEdit, onDelete }) {
  const { tr } = useLanguage()
  return (
    <div className="flex items-center gap-3 px-3 py-2 rounded-lg bg-surface-900/50 border border-surface-700 hover:border-surface-600 transition-colors group">
      <ColorSwatch hex={f.color_hex} />
      <div className="flex-1 min-w-0">
        <p className="text-xs font-medium text-surface-200 truncate">{f.name}</p>
        <p className="text-[11px] text-surface-500 truncate">{f.brand} · {f.material}</p>
      </div>
      {f.article && (
        <span className="text-[11px] font-mono text-surface-600 shrink-0 hidden sm:block">{f.article}</span>
      )}
      {isCustom && (
        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 focus-within:opacity-100 [@media(hover:none)]:opacity-100 transition-opacity shrink-0">
          <button onClick={() => onEdit(f)} className="btn-icon" aria-label={tr('Filament bearbeiten')}>✎</button>
          <HoldButton compact className="btn-icon" targetKey={f.id} onConfirm={() => onDelete(f)}
            aria-label={tr('Filament löschen')}
            hint={tr('„{0}“ wird gelöscht.', [f.brand, f.material, f.name || f.color_hex].filter(Boolean).join(' · '))}>×</HoldButton>
        </div>
      )}
    </div>
  )
}

function CustomForm({ initial, onSave, onCancel }) {
  const { tr } = useLanguage()
  const [brand, setBrand]       = useState(initial?.brand    ?? '')
  const [material, setMaterial] = useState(initial?.material ?? '')
  const [name, setName]         = useState(initial?.name     ?? '')
  const [colorHex, setColorHex] = useState(initial?.color_hex ?? '#FFFFFF')
  const [article, setArticle]   = useState(initial?.article  ?? '')
  const [saving, setSaving]     = useState(false)

  const submit = async () => {
    if (!brand || !material || !name) return
    setSaving(true)
    await onSave({ brand, material, name, color_hex: colorHex, article })
    setSaving(false)
  }

  return (
    <div className="rounded-xl border border-blue-700/40 bg-blue-950/20 p-4 space-y-3">
      <p className="text-[11px] font-semibold text-blue-300">{initial ? tr('Filament bearbeiten') : tr('Neues Filament')}</p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        <div>
          <label className="block text-[11px] text-surface-500 mb-0.5">{tr('Marke*')}</label>
          <input aria-label={tr('Marke*')} value={brand} onChange={e => setBrand(e.target.value)} placeholder={tr('z.B. Bambu Lab')} className="w-full text-[11px] h-7 py-0" />
        </div>
        <div>
          <label className="block text-[11px] text-surface-500 mb-0.5">{tr('Material*')}</label>
          <input aria-label={tr('Material*')} value={material} onChange={e => setMaterial(e.target.value)} placeholder={tr('z.B. PLA Basic')} className="w-full text-[11px] h-7 py-0" />
        </div>
        <div>
          <label className="block text-[11px] text-surface-500 mb-0.5">{tr('Name*')}</label>
          <input aria-label={tr('Name*')} value={name} onChange={e => setName(e.target.value)} placeholder={tr('z.B. Midnight Black')} className="w-full text-[11px] h-7 py-0" />
        </div>
        <div>
          <label className="block text-[11px] text-surface-500 mb-0.5">{tr('Farbe')}</label>
          <div className="flex items-center gap-2">
            <input aria-label={tr('Farbe')} type="color" value={colorHex} onChange={e => setColorHex(e.target.value)}
              className="w-8 h-7 rounded cursor-pointer border border-surface-700 p-0" />
            <input aria-label={tr('Farbe (Hex)')} value={colorHex} onChange={e => setColorHex(e.target.value)}
              placeholder="#FFFFFF" className="flex-1 text-[11px] font-mono h-7 py-0" />
          </div>
        </div>
        <div>
          <label className="block text-[11px] text-surface-500 mb-0.5">{tr('Artikel-Nr.')}</label>
          <input aria-label={tr('Artikel-Nr.')} value={article} onChange={e => setArticle(e.target.value)} placeholder={tr('z.B. AC-P01A01')} className="w-full text-[11px] font-mono h-7 py-0" />
        </div>
      </div>
      <div className="flex gap-2 pt-1">
        <button onClick={submit} disabled={saving || !brand || !material || !name}
          className="btn btn-secondary btn-sm text-xs">
          {saving ? '…' : (initial ? tr('Speichern') : tr('Hinzufügen'))}
        </button>
        <button onClick={onCancel} className="btn btn-ghost btn-sm text-xs">{tr('Abbrechen')}</button>
      </div>
    </div>
  )
}

export default function FilamentLibrary() {
  const { tr } = useLanguage()
  const [builtin, setBuiltin]       = useState([])
  const [custom, setCustom]         = useState([])
  const [loading, setLoading]       = useState(true)
  const [filterMat, setFilterMat]   = useState('Alle')
  const [search, setSearch]         = useState('')
  const [showForm, setShowForm]     = useState(false)
  const [editEntry, setEditEntry]   = useState(null)
  const [editIdx, setEditIdx]       = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const r = await filamentService.list()
      setBuiltin(r.data.builtin ?? [])
      setCustom(r.data.custom ?? [])
    } catch {
      pushToast(tr('Fehler beim Laden'), 'error')
    } finally {
      setLoading(false)
    }
  }, [])

  // Lädt beim (Wieder-)Aktivwerden der Seite neu (statt nur einmal beim Mount) —
  // z. B. nach AMS-Lernen im Hintergrund; kein F5 mehr nötig.
  useAutoRefresh(load, 0)


  const filter = (list) => list.filter(f => {
    const matchMat = filterMat === 'Alle' || f.material === filterMat
    const q = search.toLowerCase()
    const matchSearch = !q || [f.name, f.brand, f.material, f.article ?? ''].some(v => v.toLowerCase().includes(q))
    return matchMat && matchSearch
  })

  const handleAddCustom = async (data) => {
    try {
      await filamentService.addCustom(data)
      await load()
      setShowForm(false)
      pushToast(tr('Filament hinzugefügt.'), 'success')
    } catch {
      pushToast(tr('Fehler beim Speichern'), 'error')
    }
  }

  const handleUpdateCustom = async (data) => {
    try {
      await filamentService.updateCustom(editIdx, data)   // editIdx = ID des Filaments
      await load()
      setEditEntry(null); setEditIdx(null)
      pushToast(tr('Filament aktualisiert.'), 'success')
    } catch {
      pushToast(tr('Fehler beim Speichern'), 'error')
    }
  }

  const handleDelete = async (f) => {
    try {
      await filamentService.deleteCustom(f.id)
      await load()
      pushToast(tr('Gelöscht.'), 'success')
    } catch {
      pushToast(tr('Fehler beim Löschen'), 'error')
    }
  }

  const [refreshing, setRefreshing] = useState(false)
  const refreshFromAms = async () => {
    setRefreshing(true)
    try {
      const d = await deviceService.listDevices()
      const bambu = (d.data ?? []).find(x => x.device_type === 'bambu_lab')
      if (!bambu) { pushToast(tr('Kein Bambu Lab Gerät konfiguriert'), 'error'); return }
      const r = await printerService.getStatus(bambu.id)
      const slots = []
      for (const unit of (r.data?.ams?.ams ?? [])) {
        for (const tray of (unit.tray ?? [])) {
          const type = tray.tray_type || tray.tray_sub_brands || ''
          if (type) slots.push({ type, color: (tray.tray_color || '').replace('#', '').slice(0, 6) })
        }
      }
      if (!slots.length) { pushToast(tr('Kein AMS erkannt — Drucker offline oder keine Spulen?'), 'error'); return }
      const added = await learnFromAms(slots)
      await load()
      pushToast(added.length ? tr('{0} aus dem AMS hinzugefügt', added.length) : tr('AMS bereits aktuell ({0} Spulen)', slots.length), 'success')
    } catch {
      pushToast(tr('AMS konnte nicht gelesen werden'), 'error')
    } finally {
      setRefreshing(false)
    }
  }

  const handleClearAll = async () => {
    try {
      await filamentService.clearCustom()
      await load()
      pushToast(tr('Bibliothek geleert.'), 'success')
    } catch {
      pushToast(tr('Fehler beim Löschen'), 'error')
    }
  }

  // Bibliothek neu laden, sobald global etwas aus dem AMS gelernt wurde (App-Hook).
  useEffect(() => {
    const h = () => load()
    window.addEventListener('printloom:filamentsLearned', h)
    return () => window.removeEventListener('printloom:filamentsLearned', h)
  }, [load])

  const filteredBuiltin = filter(builtin)
  const filteredCustom  = filter(custom)

  const builtinMaterialGroups = filteredBuiltin.reduce((acc, f) => {
    ;(acc[f.material] ??= []).push(f)
    return acc
  }, {})

  return (
    <div className="space-y-6">
      {/* Header */}
      <PageHeader title={tr('Filamente')}
        subtitle={tr('Automatisch aus dem aktiven AMS gelernt + manuell · {0} Filament(e)', custom.length)} />

      {/* Search + Filter */}
      <div className="flex flex-wrap gap-2 items-center">
        <input aria-label={tr('Suchen…')}
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder={tr('Suchen…')}
          className="text-[11px] h-7 py-0 w-44"
        />
        <div className="flex flex-wrap gap-1">
          {MATERIALS.map(m => (
            <button
              key={m}
              onClick={() => setFilterMat(m)}
              className={`hit text-xs px-2 rounded-full border transition-colors ${
                filterMat === m
                  ? 'bg-select text-ink border-edge'
                  : 'border-surface-700/50 text-surface-500 hover:text-surface-300'
              }`}
            >{tr(m)}</button>
          ))}
        </div>
      </div>

      {loading && <p className="text-xs text-surface-600">{tr('Lade…')}</p>}

      {/* Custom filaments */}
      <div className="card space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <p className="section-label">{tr('Filamente (AMS + manuell)')}</p>
          <div className="flex items-center gap-2">
            <BusyButton busy={refreshing} busyLabel={tr('Lese AMS…')} onClick={refreshFromAms} disabled={refreshing} className="btn btn-ghost btn-sm text-xs">{tr('↻ Aus AMS aktualisieren')}</BusyButton>
            {custom.length > 0 && (
              <HoldButton onConfirm={handleClearAll} targetKey={`alle:${custom.length}`}
                hint={tr('Die gesamte Filament-Bibliothek wird geleert. Danach wird sie wieder aus dem aktiven AMS gelernt.')}>
                {tr('Alle löschen')}
              </HoldButton>
            )}
            <button
              onClick={() => { setShowForm(true); setEditEntry(null); setEditIdx(null) }}
              className="btn btn-ghost btn-sm text-xs"
            >{tr('+ Manuell hinzufügen')}</button>
          </div>
        </div>
        <p className="text-[11px] text-surface-600 -mt-1">
          {tr('Neu geladene Spulen im AMS werden automatisch erkannt und hier ergänzt (mit Hinweis unten).')}
        </p>

        {(showForm && !editEntry) && (
          <CustomForm
            onSave={handleAddCustom}
            onCancel={() => setShowForm(false)}
          />
        )}

        {editEntry && (
          <CustomForm
            initial={editEntry}
            onSave={handleUpdateCustom}
            onCancel={() => { setEditEntry(null); setEditIdx(null) }}
          />
        )}

        {filteredCustom.length === 0 && !showForm && !editEntry ? (
          <p className="text-[11px] text-surface-600 py-2">{tr('Noch keine Filamente. Lade Spulen ins AMS (werden automatisch erkannt) oder füge manuell hinzu.')}</p>
        ) : (
          <div className="grid gap-1.5 sm:grid-cols-2">
            {filteredCustom.map((f) => (
              <FilamentCard
                key={f.id} f={f} isCustom
                onEdit={(entry) => { setEditIdx(entry.id); setEditEntry(entry); setShowForm(false) }}
                onDelete={handleDelete}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
