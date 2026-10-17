import { LIMITS } from '../config/limits'
import { formatNumber } from '../lib/format'

export type LimitRow = 'comfort' | 'setpoint' | 'co2Vent' | 'co2Compliance' | 'co2Alert' | 'pm25Purifier' | 'pm25Compliance' | 'pm25Alert'

const ALL_LIMIT_ROWS: LimitRow[] = ['comfort', 'setpoint', 'co2Vent', 'co2Compliance', 'co2Alert', 'pm25Purifier', 'pm25Compliance', 'pm25Alert']

const LABELS: Record<LimitRow, string> = {
  comfort: 'Konfor bandı',
  setpoint: 'Klima setpoint aralığı',
  co2Vent: 'CO₂: havalandırma aç / kapat',
  co2Compliance: 'CO₂ uyum limiti',
  co2Alert: 'CO₂ alarmı',
  pm25Purifier: 'PM2.5: temizleyici aç / kapat',
  pm25Compliance: 'PM2.5 uyum limiti',
  pm25Alert: 'PM2.5 alarmı',
}

/** Read-only view of config/limits.ts. */
export function LimitsTable({ rows = ALL_LIMIT_ROWS }: { rows?: LimitRow[] }) {
  const range = (min: number, max: number, unit: string) => `${formatNumber(min)}–${formatNumber(max)} ${unit}`
  const values: Record<LimitRow, string> = {
    comfort: `${range(LIMITS.comfortBandC.min, LIMITS.comfortBandC.max, '°C')}, ${LIMITS.comfortAlertMinutes} dk sürerse`,
    setpoint: range(LIMITS.setpointRangeC.min, LIMITS.setpointRangeC.max, '°C'),
    co2Vent: `> ${LIMITS.co2Ppm.ventilationOn} / < ${LIMITS.co2Ppm.ventilationOff} ppm`,
    co2Compliance: `< ${LIMITS.co2Ppm.compliance} ppm`,
    co2Alert: `> ${LIMITS.co2Ppm.alert} ppm, ${LIMITS.co2Ppm.alertMinutes} dk sürerse`,
    pm25Purifier: `> ${LIMITS.pm25UgM3.purifierOn} / < ${LIMITS.pm25UgM3.purifierOff} µg/m³`,
    pm25Compliance: `< ${LIMITS.pm25UgM3.compliance} µg/m³`,
    pm25Alert: `> ${LIMITS.pm25UgM3.alert} µg/m³, ${LIMITS.pm25UgM3.alertMinutes} dk sürerse`,
  }
  return (
    <div className="table-wrap">
      <table className="limits-table">
        <thead><tr><th scope="col">Limit</th><th scope="col">Değer</th></tr></thead>
        <tbody>
          {rows.map((row) => <tr key={row}><th scope="row">{LABELS[row]}</th><td>{values[row]}</td></tr>)}
        </tbody>
      </table>
    </div>
  )
}
