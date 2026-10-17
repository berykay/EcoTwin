import { PlannedPage } from '../components/PlannedPage'

export function ComparisonPage() {
  return (
    <PlannedPage
      title="Twin ve manuel baseline karşılaştırması"
      description="Aynı senaryonun twin ve baseline koşuları yan yana: toplam enerji, konfor uyumu, hava kalitesi uyumu ve tasarruf."
      useCase="XII"
      requirements={[
        { id: 'UR-UX-06', text: 'Aynı senaryonun twin ve baseline koşusu için toplam enerji, konfor uyumu ve hava kalitesi uyumu yan yana.' },
        { id: 'UR-PF-01', text: 'Twin koşusu bir simülasyon haftasında baseline\'a göre en az %10 enerji tasarrufu sağlar.' },
        { id: 'UR-PM-02/03', text: 'Haftalık konfor ve hava kalitesi uyumu hesaplanır.' },
        { id: 'UR-CN-04', text: '12. hafta demosunda aynı senaryonun bir twin ve bir baseline koşusu gösterilir.' },
      ]}
      needs={[
        'Senaryo ve koşu (run) kayıtları: senaryo kimliği, mod (twin/baseline), tohum',
        'Simülatörün değerlendirme kaydından özetlenen koşu metrikleri',
        'Baseline yoksa "baseline gerekli" durumu; enerji azalıp konfor düştüyse ayrı vurgu (UC-XII 2B/3B)',
      ]}
    />
  )
}
