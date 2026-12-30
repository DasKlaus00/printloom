import React from 'react'
import PageHeader from '../components/PageHeader'
import CalibrationGuide from '../components/CalibrationGuide'
import FastArm from '../components/FastArm'
import { useLanguage } from '../services/i18n'

export default function Kalibrierung({ setCurrentPage } = {}) {
  const { tr } = useLanguage()
  return (
    <div className="space-y-4">
      <PageHeader title={tr('Kalibrierung')}
        subtitle={tr('Einmal der Reihe nach einmessen, danach nur noch nachstellen. Eingemessene Werte sind sofort gespeichert, Feinjustierungen erst mit „Speichern“.')} />
      <CalibrationGuide setCurrentPage={setCurrentPage} />
      <FastArm />
    </div>
  )
}
