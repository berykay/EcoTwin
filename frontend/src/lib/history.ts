import type { TextKey } from '../i18n'
import type { HistoryQuantity } from '../types/floor'

// The quantities of the history view (UR-UX-04): label, unit, digits, the smallest
// y span (so sensor noise is not blown up), the chart colour and the devices that
// move the quantity (shown as strips above the chart).

export type Device = 'ac' | 'vent' | 'purifier' | 'window'

export const QUANTITY_INFO: Record<HistoryQuantity, {
  label: TextKey; unit: string; digits: number; minSpan: number; className: string; devices: Device[]
}> = {
  temperature_c: { label: 'hq.temp', unit: '°C', digits: 1, minSpan: 4, className: 'temp', devices: ['ac', 'window'] },
  co2_ppm: { label: 'hq.co2', unit: 'ppm', digits: 0, minSpan: 300, className: 'co2', devices: ['vent', 'window'] },
  pm25_ugm3: { label: 'hq.pm25', unit: 'µg/m³', digits: 1, minSpan: 15, className: 'pm25', devices: ['purifier', 'window'] },
  relative_humidity_pct: { label: 'hq.rh', unit: '%', digits: 0, minSpan: 15, className: 'humidity', devices: ['ac', 'window'] },
}
