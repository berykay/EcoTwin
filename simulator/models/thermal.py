"""Heat balance of one Room: two-state RC model (UR-SM-01).

Two temperatures: room air Ta (with furniture) and thermal mass Tm (walls,
floor, ceiling).

    Ca dTa/dt = H_out (T_out - Ta) + H_am (Tm - Ta) + Q
    Cm dTm/dt = H_am (Ta - Tm)     + H_core (T_core - Tm)

H_out is the envelope plus the outdoor air (leaks, open window, ventilation
after heat recovery); Q is the heat of the air conditioner (negative when
cooling) and of the people.

This is dx/dt = A x + b. With the inputs held constant during a step the exact
solution is x(t + dt) = x_eq + exp(A dt) (x - x_eq), with A x_eq = -b. For a
2x2 matrix with eigenvalues l1 > l2:

    exp(A t) = (e^(l1 t) (A - l2 I) - e^(l2 t) (A - l1 I)) / (l1 - l2)

The eigenvalues are real and different because a12 * a21 > 0.
"""

import math

from scenarios import defaults as d


def thermal_step(air_c, mass_c, params, outdoor_c, outdoor_ua_w_k, heat_w, dt_s):
    """Return (air_c, mass_c) after dt_s with constant inputs."""
    ca, cm = params.air_capacity_j_k, params.mass_capacity_j_k
    h_am, h_core = params.air_mass_ua_w_k, params.mass_core_ua_w_k

    a11 = -(outdoor_ua_w_k + h_am) / ca
    a12 = h_am / ca
    a21 = h_am / cm
    a22 = -(h_am + h_core) / cm
    b1 = (outdoor_ua_w_k * outdoor_c + heat_w) / ca
    b2 = h_core * d.CORE_TEMPERATURE_C / cm

    # Equilibrium: solve A x_eq = -b.
    det = a11 * a22 - a12 * a21
    eq_air = (a12 * b2 - a22 * b1) / det
    eq_mass = (a21 * b1 - a11 * b2) / det

    # exp(A dt) with the formula of the module docstring.
    gap = math.sqrt((a11 - a22) ** 2 + 4 * a12 * a21)   # l1 - l2
    l1 = (a11 + a22 + gap) / 2
    l2 = (a11 + a22 - gap) / 2
    e1, e2 = math.exp(l1 * dt_s), math.exp(l2 * dt_s)
    m11 = (e1 * (a11 - l2) - e2 * (a11 - l1)) / gap
    m12 = (e1 - e2) * a12 / gap
    m21 = (e1 - e2) * a21 / gap
    m22 = (e1 * (a22 - l2) - e2 * (a22 - l1)) / gap

    air_dev, mass_dev = air_c - eq_air, mass_c - eq_mass
    return (eq_air + m11 * air_dev + m12 * mass_dev,
            eq_mass + m21 * air_dev + m22 * mass_dev)


def ac_heat_w(air_c, mass_c, params, outdoor_c, outdoor_ua_w_k, other_heat_w, setpoint_c, dt_s):
    """Heat (W, negative = cooling) that brings the air to the Setpoint at the end
    of the step, limited to the capacity of the air conditioner (UR-SM-04).

    The air temperature at the end of the step is linear in the heat, so two
    trial steps give the heat needed.
    """
    trial = 1000.0
    without = thermal_step(air_c, mass_c, params, outdoor_c, outdoor_ua_w_k,
                           other_heat_w, dt_s)[0]
    with_trial = thermal_step(air_c, mass_c, params, outdoor_c, outdoor_ua_w_k,
                              other_heat_w + trial, dt_s)[0]
    needed = (setpoint_c - without) / (with_trial - without) * trial
    capacity = params.ac_capacity_w
    return max(-capacity, min(capacity, needed))
