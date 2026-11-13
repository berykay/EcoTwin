import { LIMITS } from '../config/limits'
import { t, type TextKey } from '../i18n'
import { formatNumber } from '../lib/format'

export type LimitRow = 'comfort' | 'setpoint' | 'co2Vent' | 'co2Compliance' | 'co2Alert' | 'pm25Purifier' | 'pm25Compliance' | 'pm25Alert'

const ALL_LIMIT_ROWS: LimitRow[] = ['comfort', 'setpoint', 'co2Vent', 'co2Compliance', 'co2Alert', 'pm25Purifier', 'pm25Compliance', 'pm25Alert']

/** Read-only view of config/limits.ts (the URD defaults). */
export function LimitsTable({ rows = ALL_LIMIT_ROWS }: { rows?: LimitRow[] }) {
  const range = (min: number, max: number, unit: string) => `${formatNumber(min)}–${formatNumber(max)} ${unit}`
  const lasting = (value: string, minutes: number) => t('limits.forMinutes', { value, minutes })
  const values: Record<LimitRow, string> = {
    comfort: lasting(range(LIMITS.comfortBandC.min, LIMITS.comfortBandC.max, '°C'), LIMITS.comfortAlertMinutes),
    setpoint: range(LIMITS.setpointRangeC.min, LIMITS.setpointRangeC.max, '°C'),
    co2Vent: `> ${LIMITS.co2Ppm.ventilationOn} / < ${LIMITS.co2Ppm.ventilationOff} ppm`,
    co2Compliance: `< ${LIMITS.co2Ppm.compliance} ppm`,
    co2Alert: lasting(`> ${LIMITS.co2Ppm.alert} ppm`, LIMITS.co2Ppm.alertMinutes),
    pm25Purifier: `> ${LIMITS.pm25UgM3.purifierOn} / < ${LIMITS.pm25UgM3.purifierOff} µg/m³`,
    pm25Compliance: `< ${LIMITS.pm25UgM3.compliance} µg/m³`,
    pm25Alert: lasting(`> ${LIMITS.pm25UgM3.alert} µg/m³`, LIMITS.pm25UgM3.alertMinutes),
  }
  return (
    <div className="table-wrap">
      <table className="limits-table">
        <thead><tr><th scope="col">{t('limits.limit')}</th><th scope="col">{t('limits.value')}</th></tr></thead>
        <tbody>
          {rows.map((row) => <tr key={row}><th scope="row">{t(`limits.${row}` as TextKey)}</th><td>{values[row]}</td></tr>)}
        </tbody>
      </table>
    </div>
  )
}
