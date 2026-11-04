"""Comfort score: one number from 0 (bad) to 100 (good) for a room state.

The score multiplies three parts, so one bad part pulls the whole score down:

    comfort_score = 100 * thermal * co2_factor * pm25_factor

thermal      ASHRAE 55 / ISO 7730 PMV-PPD model. thermal = 1 at the best
             possible PPD (5 % dissatisfied) and falls to 0 at PPD 50 %
             (PMV about +-1.5, between "slightly" and "warm"/"cool").
co2_factor   1 below 800 ppm, falling to 0 at 2000 ppm.
pm25_factor  1 below 15 ug/m3, falling to 0 at 75 ug/m3.

Fixed assumptions for the thermal part (we have no sensors for these):
- mean radiant temperature = air temperature
- air speed 0.1 m/s (still indoor air)
- metabolic rate 1.1 met (seated office work, ASHRAE 55 Table 5.2.1.2)
- clothing from outdoor temperature with the ASHRAE 55 clothing model, so
  people wear more in winter and less in summer.
"""

import math

import numpy as np

AIR_SPEED_M_S = 0.1
METABOLIC_RATE_MET = 1.1

# (value, factor) points; values in between are interpolated linearly.
THERMAL_POINTS_PPD = ([5.0, 50.0], [1.0, 0.0])
CO2_POINTS_PPM = ([800.0, 1200.0, 2000.0], [1.0, 0.6, 0.0])
PM25_POINTS_UG_M3 = ([15.0, 35.0, 75.0], [1.0, 0.6, 0.0])


def clothing_clo(outdoor_temperature_c):
    """Typical clothing insulation (clo) for an outdoor temperature (ASHRAE 55, 5.2.2.2)."""
    t = outdoor_temperature_c
    if t < -5.0:
        return 1.0
    if t < 5.0:
        return 0.818 - 0.0364 * t
    if t < 26.0:
        return 10 ** (-0.1635 - 0.0066 * t)
    return 0.46


def pmv(air_temperature_c, relative_humidity_pct, clothing,
        radiant_temperature_c=None, air_speed_m_s=AIR_SPEED_M_S,
        metabolic_rate_met=METABOLIC_RATE_MET):
    """Predicted mean vote (-3 cold ... +3 hot), ISO 7730 Annex D algorithm."""
    ta = air_temperature_c
    tr = ta if radiant_temperature_c is None else radiant_temperature_c

    # Water vapour pressure (Pa)
    pa = relative_humidity_pct * 10 * math.exp(16.6536 - 4030.183 / (ta + 235))
    icl = 0.155 * clothing                     # clothing insulation, m2K/W
    m = metabolic_rate_met * 58.15             # metabolic rate, W/m2 (no external work)
    fcl = 1 + 1.29 * icl if icl <= 0.078 else 1.05 + 0.645 * icl
    hc_forced = 12.1 * math.sqrt(air_speed_m_s)
    taa = ta + 273
    tra = tr + 273

    # Solve for the clothing surface temperature by iteration.
    p1 = icl * fcl
    p2 = p1 * 3.96
    p3 = p1 * 100
    p4 = p1 * taa
    p5 = 308.7 - 0.028 * m + p2 * (tra / 100) ** 4
    tcla = taa + (35.5 - ta) / (3.5 * icl + 0.1)
    xn = tcla / 100
    xf = tcla / 50
    hc = hc_forced
    for _ in range(150):
        if abs(xn - xf) <= 0.00015:
            break
        xf = (xf + xn) / 2
        hc = max(hc_forced, 2.38 * abs(100 * xf - taa) ** 0.25)
        xn = (p5 + p4 * hc - p2 * xf ** 4) / (100 + p3 * hc)
    else:
        raise ValueError("PMV iteration did not converge")
    tcl = 100 * xn - 273

    # Heat losses (W/m2)
    skin_diffusion = 3.05e-3 * (5733 - 6.99 * m - pa)
    sweating = 0.42 * (m - 58.15) if m > 58.15 else 0.0
    latent_respiration = 1.7e-5 * m * (5867 - pa)
    dry_respiration = 0.0014 * m * (34 - ta)
    radiation = 3.96 * fcl * (xn ** 4 - (tra / 100) ** 4)
    convection = fcl * hc * (tcl - ta)

    sensitivity = 0.303 * math.exp(-0.036 * m) + 0.028
    return sensitivity * (m - skin_diffusion - sweating - latent_respiration
                          - dry_respiration - radiation - convection)


def ppd(pmv_value):
    """Predicted percentage of dissatisfied (5 ... 100 %)."""
    return 100 - 95 * math.exp(-0.03353 * pmv_value ** 4 - 0.2179 * pmv_value ** 2)


def comfort_score(outdoor_temperature_c, temperature_c, relative_humidity_pct,
                  co2_ppm, pm25_ugm3):
    """Comfort score 0..100 for one room state."""
    clothing = clothing_clo(outdoor_temperature_c)
    dissatisfied = ppd(pmv(temperature_c, relative_humidity_pct, clothing))
    thermal = float(np.interp(dissatisfied, *THERMAL_POINTS_PPD))
    co2_factor = float(np.interp(co2_ppm, *CO2_POINTS_PPM))
    pm25_factor = float(np.interp(pm25_ugm3, *PM25_POINTS_UG_M3))
    return 100 * thermal * co2_factor * pm25_factor
