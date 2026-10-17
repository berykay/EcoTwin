// Default comfort and air-quality limits from the URD (sections 2.3, 3.1.3 and
// 3.1.7). The Operator will be able to change them (UR-CT-10) once the backend
// stores them; until then the UI reads these values from one place.
export const LIMITS = {
  comfortBandC: { min: 20, max: 24 },
  setpointRangeC: { min: 18, max: 26 },
  co2Ppm: {
    ventilationOn: 900,
    ventilationOff: 700,
    /** UR-PF-03: occupied rooms stay below this for 90 % of occupied minutes. */
    compliance: 1000,
    alert: 1200,
    alertMinutes: 10,
  },
  pm25UgM3: {
    purifierOn: 15,
    purifierOff: 10,
    /** WHO 2021 guideline, UR-PF-04. */
    compliance: 15,
    alert: 35,
    alertMinutes: 10,
  },
  comfortAlertMinutes: 15,
} as const
