# Simulator physics

The physics computes the **true** state of every Room once per simulated
minute. These values go only to the Evaluation Log; everything else (the twin,
the backend, the dashboard) sees sensor readings (see [sensors.md](sensors.md)).

Code: `simulator/models/` (`floor.py`, `thermal.py`, `air.py`, `hvac.py`,
`baseline.py`) and `simulator/scenarios/defaults.py` (all parameters).

## 1. Assumptions

- Each Room is one **well-mixed** volume of air: no temperature or
  concentration differences inside a Room.
- Rooms exchange neither heat nor air with each other; each Room exchanges heat
  with outdoors and with the building core (corridor, other floors) held at
  $T_{core} = 19\ °C$.
- Time advances in steps $k = 0, 1, \dots$ of $\Delta t = 60\ \mathrm{s}$; step
  $k$ covers $[t_0 + k\Delta t,\ t_0 + (k+1)\Delta t)$.
- All inputs are **held constant within a step**. With constant inputs every
  equation below is linear, so each step is solved **exactly** (no numerical
  integration error).

## 2. Inputs, state and initial state

Inputs of step $k$:

| Symbol | Meaning | Source |
| --- | --- | --- |
| $T_{out}, RH_{out}, P_{out}$ | outdoor temperature, relative humidity, PM2.5 | `weather.csv`, linearly interpolated at the step start |
| $N$ | people in the Room | `occupancy.csv`: state after all events inside the step |
| $w \in \{0,1\}$ | window open | `occupancy.csv`, same rule |
| $a, T_{set}$ | air conditioner on, its Setpoint | device rule (Baseline Run) or the twin's Commands |
| $v \in \{0,1\}$ | ventilation unit on (Classrooms only) | same |
| $p \in \{0,1\}$ | air purifier on | same |

State of a Room:

| Symbol | Meaning | Unit |
| --- | --- | --- |
| $T_a$ | room air (with furniture) temperature | °C |
| $T_m$ | thermal mass (walls, floor, ceiling) temperature | °C |
| $C$ | CO₂ concentration | ppm |
| $P$ | PM2.5 concentration | µg/m³ |
| $W$ | humidity ratio | g water / kg dry air |

Initial state at $t_0$: $T_a = T_m = 18\ °C$, $C = 420\ \mathrm{ppm}$,
$P = P_{out}(t_0)$, $W = W_{out}(t_0)$.

## 3. Air flows

$$
Q_{inf} = \frac{n_{inf} V}{3600}, \qquad
Q_{win} = \frac{4\,V}{3600}\, w, \qquad
Q_{vent} = \frac{1200}{3600}\, v, \qquad
Q = Q_{inf} + Q_{win} + Q_{vent} \qquad [\mathrm{m^3/s}]
$$

$V$ is the Room volume and $n_{inf}$ its leak rate in air changes per hour; an
open window adds 4 air changes per hour; the ventilation unit supplies
1200 m³/h of outdoor air (SDD Table 12).

## 4. Heat: two-node RC model (`thermal.py`)

$$
C_a \frac{dT_a}{dt} = H_{out}(T_{out} - T_a) + H_{am}(T_m - T_a) + \Phi
$$

$$
C_m \frac{dT_m}{dt} = H_{am}(T_a - T_m) + H_{core}(T_{core} - T_m)
$$

with the heat loss to outdoors and the heat added

$$
H_{out} = UA_{env} + \rho c_p \left(Q_{inf} + Q_{win} + (1-\eta)\,Q_{vent}\right),
\qquad
\Phi = 75\,N + \Phi_{ac} \quad [\mathrm{W}]
$$

- $\rho c_p = 1.2 \times 1005 = 1206\ \mathrm{J/(m^3\,K)}$ (air).
- $\eta = 0.7$: share of exhaust heat the ventilation unit returns.
- $UA_{env}$: walls and windows to outdoors; $H_{am}$: air to thermal mass;
  $H_{core}$: thermal mass to the building core.
- 75 W of sensible heat per person.

**Exact step.** With $x = (T_a, T_m)^\top$ the system is $\dot x = A x + b$:

$$
A = \begin{pmatrix}
-\dfrac{H_{out} + H_{am}}{C_a} & \dfrac{H_{am}}{C_a} \\[2ex]
\dfrac{H_{am}}{C_m} & -\dfrac{H_{am} + H_{core}}{C_m}
\end{pmatrix},
\qquad
b = \begin{pmatrix}
\dfrac{H_{out} T_{out} + \Phi}{C_a} \\[2ex]
\dfrac{H_{core} T_{core}}{C_m}
\end{pmatrix}
$$

$$
x_{eq} = -A^{-1} b, \qquad x_{k+1} = x_{eq} + e^{A\Delta t}\,(x_k - x_{eq})
$$

$A$ has two real, distinct, negative eigenvalues $\lambda_1 > \lambda_2$ (a
slow mode, mostly the thermal mass, and a fast one, mostly the air), because
$A_{12}A_{21} > 0$. The matrix exponential is then

$$
e^{A\Delta t} = \frac{e^{\lambda_1 \Delta t}(A - \lambda_2 I) - e^{\lambda_2 \Delta t}(A - \lambda_1 I)}{\lambda_1 - \lambda_2}
$$

## 5. Air conditioner (`thermal.py`, `hvac.py`)

The air conditioner is a heat pump that heats or cools. While it is On it
delivers the heat that brings the air exactly to the Setpoint at the end of the
step, limited to its rated capacity $\Phi_{max}$:

$$
\Phi_{ac} = \mathrm{clip}\left(\Phi^*,\ -\Phi_{max},\ \Phi_{max}\right),
\qquad T_a(t_{k+1};\ \Phi^*) = T_{set}
$$

$T_a(t_{k+1})$ is affine in $\Phi$, so two trial evaluations of the exact step
give $\Phi^*$. $\Phi_{ac} < 0$ is cooling. It is computed from the state at the
start of the step. While it is in Standby, $\Phi_{ac} = 0$.

Electrical power and energy:

$$
P_{ac} = \frac{|\Phi_{ac}|}{COP} + P_{fan} \ \ (\text{On}), \qquad COP = 3
$$

$$
E = \frac{P\,\Delta t}{3600}\ [\mathrm{Wh}], \quad
P_{vent} = 300\ \mathrm{W}, \quad P_{pur} = 40\ \mathrm{W}
$$

## 6. CO₂, PM2.5 and humidity: mass balances (`air.py`)

Each quantity $x$ follows $V\,\dot x = \text{inflow} - L\,x$ with constant inflow and loss rate $L$ [m³/s]. Its exact step is

$$
x_{k+1} = x_{eq} + (x_k - x_{eq})\, e^{-(L/V)\Delta t},
\qquad x_{eq} = \frac{\text{inflow}}{L},
\qquad \tau = \frac{V}{L}
$$

### CO₂

$$
V \frac{dC}{dt} = Q\,(C_{out} - C) + N g \cdot 10^6
$$

$C_{out} = 420\ \mathrm{ppm}$, $g = 5.2 \times 10^{-6}\ \mathrm{m^3/s}$ per
person (0.0052 L/s, seated adult). $L = Q$.

### PM2.5

$$
V \frac{dP}{dt} = \left(\pi_{inf} Q_{inf} + \pi_{win} Q_{win} + \pi_{vent} Q_{vent}\right) P_{out}
+ \frac{N s}{3600} - L\,P
$$

$$
L = Q + \frac{\lambda_{dep} V}{3600} + q_{pur}\, p
$$

- Penetration (share of outdoor PM2.5 that gets in): $\pi_{inf} = 0.8$ (leaks),
  $\pi_{win} = 1.0$, $\pi_{vent} = 0.3$ (the supply filter).
- Settling on surfaces: $\lambda_{dep} = 0.2$ per hour.
- Purifier clean-air delivery rate: $q_{pur} = 300/3600\ \mathrm{m^3/s}$ (SDD Table 12).
- Particles raised or brought in by people: $s = 15\ \mathrm{µg/h}$ per person
  in offices, $45\ \mathrm{µg/h}$ in Classrooms.

### Humidity

$$
\rho V \frac{dW}{dt} = \rho Q\,(W_{out} - W) + N m_w
$$

$m_w = 0.0139\ \mathrm{g/s}$ per person (about 50 g/h); $L = Q$. Relative
humidity is derived from $W$ and the air temperature, at the atmospheric
pressure of Ankara ($P_{atm} = 91\ \mathrm{kPa}$, about 900 m):

$$
e = \frac{W P_{atm}}{622 + W}, \qquad
e_s(T) = 0.6108\, \exp\!\left(\frac{17.27\,T}{T + 237.3}\right) \ \ [\mathrm{kPa}], \qquad
RH = \min\!\left(100,\ 100\,\frac{e}{e_s(T_a)}\right)
$$

and the outdoor humidity ratio from the weather:

$$
e_{out} = \frac{RH_{out}}{100}\, e_s(T_{out}), \qquad W_{out} = \frac{622\, e_{out}}{P_{atm} - e_{out}}
$$

Heating the air therefore lowers its relative humidity at the same water content.

## 7. One step (`floor.step_room`)

1. Air flows $Q_{inf}, Q_{win}, Q_{vent}$ from $w$ and $v$; then $H_{out}$.
2. $\Phi_{ac}$ from the state at the start of the step (if the AC is On).
3. Exact two-node step for $(T_a, T_m)$ with $\Phi = 75N + \Phi_{ac}$.
4. Exact first-order steps for $C$, $P$, $W$.
5. $RH$ from $W$ and the new $T_a$; energy of every device.

Because each step is exact for constant inputs, the result does not depend on
the step size (two 30 s steps give the same state as one 60 s step), values
never overshoot their equilibrium, and the same Scenario always gives the same
true values (TS-03).

## 8. Parameters

Per Room type, from the browser prototype used for the SDD design check;
device sizes from SDD Table 12. The capacities are
$C_a = 6000\,V$ and $C_m = 60000\,V$ [J/K], the couplings
$H_{am} = 3\,U_{int}$ and $H_{core} = U_{int}$.

| | Head office | Faculty office | Classroom |
| --- | --- | --- | --- |
| $V$ [m³] | 75 | 45 | 210 |
| $n_{inf}$ [1/h] | 1.0 | 1.0 | 0.4 |
| $UA_{env}$ [W/K] | 28 | 20 | 90 |
| $U_{int}$ [W/K] | 55 | 45 | 120 |
| $H_{am}$ / $H_{core}$ [W/K] | 165 / 55 | 135 / 45 | 360 / 120 |
| $C_a$ / $C_m$ [MJ/K] | 0.45 / 4.5 | 0.27 / 2.7 | 1.26 / 12.6 |
| $\Phi_{max}$ (AC) [kW] | 3.5 | 2.5 | 7.0 |
| $P_{fan}$ [W] | 35 | 30 | 90 |
| Ventilation unit | no | no | yes |
| $s$ [µg/h per person] | 15 | 15 | 45 |

Example time constants of CO₂ ($\tau = V/Q$): a Classroom with the ventilation
unit On about 10 min, Off about 2.5 h; an office with the window closed about
1 h, open about 12 min.

## 9. Device rule of a Baseline Run (`baseline.py`)

On weekdays every device is On from 08:00 to 18:00 with $T_{set} = 22\ °C$; at
all other times everything is in Standby. In a Twin Run the twin's Commands set
the devices instead (devices start in Standby).

## 10. Not modelled

Solar gains; dehumidification by the air conditioner; heat or air exchange
between Rooms; gradients inside a Room; the dynamics of the air conditioner
itself (it reaches the Setpoint exactly when its capacity allows); device
faults. The model is plausible and explainable, not calibrated against a real
building.
