"""CO2, PM2.5 and humidity balances of one well-mixed Room (UR-SM-02, UR-SM-03).

Each quantity x follows a linear first-order balance

    V dx/dt = inflow - loss_rate * x

With the inputs held constant during a step, the exact solution is an
exponential approach to the equilibrium x_eq = inflow / loss_rate:

    x(t + dt) = x_eq + (x(t) - x_eq) * exp(-dt * loss_rate / V)

so the result does not depend on how a period is split into steps.
"""

import math

from scenarios import defaults as d


def approach(value, equilibrium, rate_per_s, dt_s):
    """Exact step of dx/dt = rate * (equilibrium - x)."""
    return equilibrium + (value - equilibrium) * math.exp(-rate_per_s * dt_s)


def co2_step(co2_ppm, volume_m3, air_flow_m3_s, people, dt_s):
    """CO2 (ppm) after dt_s; air_flow is all outdoor air (leaks, window, ventilation)."""
    source_m3_s = people * d.CO2_PER_PERSON_M3_S
    equilibrium = d.OUTDOOR_CO2_PPM + source_m3_s / air_flow_m3_s * 1e6
    return approach(co2_ppm, equilibrium, air_flow_m3_s / volume_m3, dt_s)


def pm25_step(pm25_ugm3, volume_m3, flows_m3_s, outdoor_pm25_ugm3, people,
              pm25_per_person_ug_h, purifier_on, dt_s):
    """PM2.5 (ug/m3) after dt_s.

    flows_m3_s: dict with the infiltration, window and ventilation air flows.
    """
    inflow_m3_s = (flows_m3_s["infiltration"] * d.PM25_PENETRATION_INFILTRATION
                   + flows_m3_s["window"] * d.PM25_PENETRATION_WINDOW
                   + flows_m3_s["ventilation"] * d.PM25_PENETRATION_VENTILATION)
    removal_m3_s = (sum(flows_m3_s.values())
                    + d.PM25_DEPOSITION_ACH * volume_m3 / 3600
                    + (d.PURIFIER_CADR_M3_H / 3600 if purifier_on else 0.0))
    source_ug_s = inflow_m3_s * outdoor_pm25_ugm3 + people * pm25_per_person_ug_h / 3600
    return approach(pm25_ugm3, source_ug_s / removal_m3_s, removal_m3_s / volume_m3, dt_s)


def humidity_ratio_step(ratio_g_kg, volume_m3, air_flow_m3_s, outdoor_ratio_g_kg, people, dt_s):
    """Humidity ratio (g water per kg dry air) after dt_s."""
    air_kg_s = air_flow_m3_s * d.AIR_DENSITY_KG_M3
    equilibrium = outdoor_ratio_g_kg + people * d.MOISTURE_PER_PERSON_G_S / air_kg_s
    return approach(ratio_g_kg, equilibrium, air_flow_m3_s / volume_m3, dt_s)


def saturation_pressure_kpa(temperature_c):
    """Saturation vapour pressure of water (Tetens formula)."""
    return 0.6108 * math.exp(17.27 * temperature_c / (temperature_c + 237.3))


def relative_humidity_pct(ratio_g_kg, temperature_c):
    """Relative humidity from humidity ratio and air temperature, at most 100 %."""
    vapour = ratio_g_kg * d.ATMOSPHERIC_PRESSURE_KPA / (622 + ratio_g_kg)
    return min(100.0, 100 * vapour / saturation_pressure_kpa(temperature_c))


def humidity_ratio_g_kg(relative_humidity, temperature_c):
    """Humidity ratio from relative humidity (%) and air temperature."""
    vapour = relative_humidity / 100 * saturation_pressure_kpa(temperature_c)
    return 622 * vapour / (d.ATMOSPHERIC_PRESSURE_KPA - vapour)
