import { useTwin } from '../app/contexts'
import { HistoryChart } from '../components/HistoryChart'
import { PlannedPage } from '../components/PlannedPage'
import { runSamples } from '../lib/readings'

export function HistoryPage() {
  const { room, latest, feed } = useTwin()
  const samples = runSamples(room?.history ?? [], latest)

  return (
    <PlannedPage
      title="Konfor ve hava kalitesi geçmişi"
      description="Oda, ölçüm ve zaman aralığı seçilerek geçmiş çizilir; limit dışı dönemler işaretlenir."
      useCase="II"
      requirements={[
        { id: 'UR-UX-04', text: 'Seçilen oda, büyüklük ve zaman aralığı için geçmiş; konfor bandı ve hava kalitesi limitleri dışındaki dönemler işaretli.' },
        { id: 'UR-DA-08', text: 'Her telemetri örneği sensörüyle birlikte kaydedilir.' },
      ]}
      needs={[
        'Oda, büyüklük ve aralık parametreli geçmiş API\'si (ör. GET /api/rooms/{id}/history?quantity=&from=&to=)',
        'Odanın doluluk dönemleri (limit dışı yalnız dolu dakikalarda sayılır)',
        'Seçilen aralıkta veri yoksa boş durum (UC-II 4B)',
      ]}
      available={(
        <>
          <p className="muted">Derslik 1 için son 60 simülasyon dakikası (CO₂ ve sıcaklık). Oda, ölçüm ve aralık seçimi henüz yok.</p>
          <HistoryChart samples={samples} live={feed === 'live' && latest !== null} />
        </>
      )}
    />
  )
}
