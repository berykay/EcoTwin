import { PlannedPage } from '../components/PlannedPage'

export function EnergyPage() {
  return (
    <PlannedPage
      title="Günlük enerji tüketimi"
      description="Seçilen simülasyon gününde her odanın kWh tüketimi ve cihazlara dağılımı."
      useCase="III"
      requirements={[
        { id: 'UR-UX-05', text: 'Seçilen simülasyon günü için her odanın tüketimi ve cihazlara dağılımı.' },
        { id: 'UR-PM-01', text: 'Her oda için günlük kWh, simülasyon saati 24:00\'te hesaplanır.' },
        { id: 'UR-SM-04', text: 'Simülatör her adımda cihaz enerjisini çalışma durumu ve anma gücünden hesaplar.' },
      ]}
      needs={[
        'Simülatörde klima, temizleyici, havalandırma ve armatür için enerji sayacı telemetrisi',
        'Günlük özet API\'si (oda × cihaz × kWh)',
        'Gün henüz simüle edilmediyse "veri yok" durumu (UC-III 2B)',
      ]}
    />
  )
}
