import { can, useRole } from '../app/contexts'
import { LimitsTable } from '../components/LimitsTable'
import { PlannedPage } from '../components/PlannedPage'
import type { ControlMode } from '../types/domain'

const MODES: Array<{ mode: ControlMode; label: string }> = [
  { mode: 'manual', label: 'Manuel baseline' },
  { mode: 'rule', label: 'Kural tabanlı' },
  { mode: 'predictive', label: 'Tahmine dayalı' },
]

export function SettingsPage() {
  const { role } = useRole()

  if (!can.changeSettings(role)) {
    return (
      <div className="page">
        <h1 className="page-title">Kontrol ve limit ayarları</h1>
        <p className="card muted">Bu sayfa yalnız Operatör rolüne açıktır (UR-CN-05).</p>
      </div>
    )
  }

  return (
    <PlannedPage
      title="Kontrol ve limit ayarları"
      description="Kontrol modu, konfor ve hava kalitesi limitleri, override süresi ve simülasyon hızı."
      useCase="—"
      requirements={[
        { id: 'UR-CT-09', text: 'Operatör kontrol modunu seçer: manuel baseline, kural tabanlı veya tahmine dayalı.' },
        { id: 'UR-CT-10', text: 'Operatör her oda için konfor bandını ve hava kalitesi limitlerini ayarlar.' },
        { id: 'UR-RC-03', text: 'Override süresi Operatör tarafından ayarlanır.' },
        { id: 'UR-SM-08', text: 'Simülatör, Operatörün seçtiği 1–600 hız katsayısıyla çalışır.' },
        { id: 'UR-CN-05', text: 'Mod ve limit değişikliği yalnız Operatör rolüne açıktır.' },
      ]}
      needs={[
        'Ayarları okuyan/yazan backend uç noktaları ve gerçek rol doğrulaması',
        'Simülatöre hız ve senaryo komutu (MQTT veya API)',
      ]}
    >
      <div className="planned-grid">
        <section className="card" aria-labelledby="mode-title">
          <h2 id="mode-title" className="panel-title">Kontrol modu</h2>
          <fieldset className="mode-options" disabled aria-describedby="settings-readonly">
            <legend className="sr-only">Kontrol modu</legend>
            {MODES.map(({ mode, label }) => (
              <label key={mode}><input type="radio" name="mode" value={mode} /> {label}</label>
            ))}
          </fieldset>
          <div className="setting-row"><span>Override süresi</span><span>—</span></div>
          <div className="setting-row"><span>Simülasyon hız katsayısı (1–600)</span><span>—</span></div>
          <p id="settings-readonly" className="muted">Salt okunur: kaydetmek için backend uç noktası gerekiyor.</p>
        </section>
        <section className="card" aria-labelledby="limits-title">
          <h2 id="limits-title" className="panel-title">Limitler (URD varsayılanları)</h2>
          <LimitsTable />
        </section>
      </div>
    </PlannedPage>
  )
}
