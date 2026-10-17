import { LimitsTable } from '../components/LimitsTable'
import { PlannedPage } from '../components/PlannedPage'

export function AlertsPage() {
  return (
    <PlannedPage
      title="Alarmlar"
      description="Konfor, hava kalitesi, pencere, sensör, bağlantı ve anomali alarmlarının listesi."
      useCase="VIII, IX, X"
      requirements={[
        { id: 'UR-AL-01..03', text: 'Dolu odada konfor, CO₂ ve PM2.5 koşulları süre eşiğini aşınca alarm.' },
        { id: 'UR-AL-04', text: 'Her alarm, oluşturulduktan sonra 5 sn içinde panoda görünür.' },
        { id: 'UR-DA-07', text: 'Bir sensörden 180 sn örnek gelmezse sensör alarmı.' },
        { id: 'UR-WN-02', text: 'Pencere açıkken klima çalışıyorsa pencere alarmı.' },
      ]}
      needs={[
        'Alarm kuralları backend\'de (doluluk ve süre koşulu dahil); arayüz alarm üretmez',
        'Alarm listesi API\'si veya canlı akış (oda, tür, başlama/bitiş zamanı)',
      ]}
    >
      <section className="card" aria-labelledby="alert-conditions">
        <h2 id="alert-conditions" className="panel-title">URD alarm koşulları (yapılandırmadan)</h2>
        <LimitsTable rows={['co2Alert', 'pm25Alert', 'comfort']} />
      </section>
    </PlannedPage>
  )
}
