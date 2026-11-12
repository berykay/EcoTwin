// Scale of the floor plan tint (CO₂ in ppm).
const CO2_SCALE = { min: 400, max: 2000 } as const

function co2Position(ppm: number) {
  return Math.min(1, Math.max(0, (ppm - CO2_SCALE.min) / (CO2_SCALE.max - CO2_SCALE.min)))
}

/** Hue for the plan tint: teal for low values through amber to red-orange. */
export function co2Hue(ppm: number) {
  const t = co2Position(ppm)
  return Math.round(172 - t * 160)
}
