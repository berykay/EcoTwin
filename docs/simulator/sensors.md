# Simulated sensors

The sensor layer turns the true Room state of the physics
([physics.md](physics.md)) into the readings that leave the simulator (IF-01).
It never feeds back into the physics. Code: `simulator/generators/sensors.py`
(readings, noise, energy meters) and `simulator/models/faults.py` (faults).
`data/generation/add_noise.py` applies the same model offline to an Evaluation
Log (without faults).

Every Room has a temperature/humidity sensor `<room>.th` (SHT40) and an
air-quality sensor `<room>.aq` (SCD41 for CO₂, SPS30 for PM2.5).

## 1. Reading

For a quantity $q \in \{T, RH, CO_2, PM_{2.5}\}$ with true value $x_t$ at the
end of step $t$:

$$
y_t = \mathrm{round}\!\left(\mathrm{clip}\!\left(x_t + o_q\,a_q(x_t) + e_{q,t},\ [\ell_q, u_q]\right),\ r_q\right)
$$

| Quantity | Range $[\ell_q, u_q]$ | Resolution $r_q$ | Accuracy $a_q(x)$ (SDD Table 11) |
| --- | --- | --- | --- |
| Temperature | −40 … 125 °C | 0.1 °C | 0.2 °C |
| Relative humidity | 0 … 100 % | 0.1 % | 1.8 % |
| CO₂ | 400 … 5000 ppm | 1 ppm | $50 + 0.025x$ up to 1000 ppm, $50 + 0.03x$ above |
| PM2.5 | 0 … 1000 µg/m³ | 0.1 µg/m³ | 10 up to 100 µg/m³, $0.1x$ above |

- $o_q \sim \mathcal{U}(-0.5, 0.5)$: the sensor's **calibration offset** as a
  share of its accuracy, drawn once per sensor and quantity and fixed for the
  run.
- $e_{q,t}$: the Room's **noise process** (section 2).

## 2. Noise: each Room's Gaussian process

Let $z_t \in \mathbb{R}^4$ be a latent process with one component per quantity:

$$
z_t = \Phi\, z_{t-1} + \sqrt{I - \Phi^2}\ \varepsilon_t,
\qquad \varepsilon_t \sim \mathcal{N}(0, I),
\qquad z_0 \sim \mathcal{N}(0, I)
$$

$$
\Phi = \mathrm{diag}(\varphi_q), \qquad \varphi_q = e^{-\Delta t/\tau_q}
$$

and the noise

$$
e_t = D(s_{t-1})\ L\ z_t
$$

- $s_{t-1}$ is the Room's **previous** state: its true values and its context
  $c \in \{\text{occupied},\ \text{window open},\ \text{AC on},\ \text{ventilation on}\}$.
- $L$ is the Cholesky factor of the Room's noise correlation matrix $R = L L^\top$.
- $D(s) = \mathrm{diag}(\sigma_q(s))$ holds the spreads:

$$
\sigma_q(s) = \kappa\ a_q(x_q) \prod_{c\ \text{active in}\ s} f_{c,q}
$$

**Properties.**

- Zero mean, and at every step $e_t \sim \mathcal{N}\!\left(0,\ D(s_{t-1})\,R\,D(s_{t-1})\right)$:
  each component of $z_t$ has unit variance at all times, because the shrink
  $\varphi$ removes exactly the variance $1 - \varphi^2$ that the innovation adds.
- **AR(1) in time:** $E[z_{t+k} \mid z_t] = \Phi^k z_t$. The noise is pulled
  back towards 0, and its autocorrelation $\varphi_q^k = e^{-k\Delta t/\tau_q}$
  decays monotonically: the exponential (Ornstein–Uhlenbeck) kernel, with no
  periodicity.
- Given the physics path, $e$ is a zero-mean Gaussian process with

$$
\mathrm{Cov}(e_t, e_u) = D_t\, L\, \Phi^{|t-u|} L^\top D_u, \qquad D_t = D(s_{t-1})
$$

**Parameters** (`OFFICE_NOISE`, `CLASSROOM_NOISE`; single Rooms can be
overridden in `PER_ROOM_NOISE`):

| | T | RH | CO₂ | PM2.5 |
| --- | --- | --- | --- | --- |
| $\kappa$ (share of accuracy) | 0.15 | 0.15 | 0.15 | 0.15 |
| $\tau_q$ [min] | 5 | 5 | 3 | 2 |
| $f_{\text{occupied}}$ office / Classroom | 1.5 / 1.8 | 1.2 / 1.4 | 1.5 / 1.8 | 1.3 / 1.6 |
| $f_{\text{window open}}$ | 2.0 | 1.5 | 1.2 | 2.0 |
| $f_{\text{AC on}}$ | 1.3 | 1.1 | 1.0 | 1.0 |
| $f_{\text{ventilation on}}$ | 1.2 | 1.2 | 1.2 | 1.2 |

Correlations: $\rho(T, RH) = -0.5$ (both from one SHT40 chip: a temperature
error gives an opposite humidity error), $\rho(T, CO_2) = 0.1$, all others 0.

Typical sizes: CO₂ about ±10 ppm in an empty Room, ±20–25 ppm in an occupied
Classroom; temperature about ±0.03–0.1 °C, of the order of the 0.1 °C resolution.

## 3. Faults (`faults.py`)

Faults come from the Scenario's optional `faults.yaml`: a list of
`{type, target, start, end}` with a sensor id as target. While a fault is active
($\text{start} \le t < \text{end}$):

| Type | Effect |
| --- | --- |
| `sensor_spike` | the sensor reports impossible values for every quantity it measures: −40 °C and 0 % RH (`.th`), 0 ppm CO₂ and 1000 µg/m³ PM2.5 (`.aq`) |
| `sensor_dropout` | the sensor reports nothing: its samples are missing from IF-01 |
| `stuck_sensor` | the stuck sensor of the URD's Fault list: every quantity of the sensor keeps the reading of the fault's first step (`.th` temperature and RH, `.aq` CO₂ and PM2.5); EcoTwin should raise its stuck-Sensor Alert in an Occupied Room (UR-PM-08) |

A dropout hides the other faults of the same sensor and a stuck sensor hides a
spike; a stuck sensor that drops out keeps its frozen reading when it reports
again. The noise process advances during a fault too, so a fault changes no
other reading.

**Poisson process** (`tools/make_mock_scenario.py`, `FAULT_TYPES`). For every
sensor and type, the gaps between malfunctions are exponential, measured from
the end of the previous one, and each duration is uniform in whole minutes:

$$
G \sim \mathrm{Exp}(1/\mu), \qquad \text{duration} \sim \mathcal{U}\{d_{min}, \dots, d_{max}\}\ \mathrm{min}
$$

| Type | Mean gap $\mu$ | Duration | Per week (18 sensors) |
| --- | --- | --- | --- |
| `sensor_spike` | 6 h | 1–3 min | about 500 |
| `sensor_dropout` | 1 week | 10–180 min | about 18 |
| `stuck_sensor` | 2 weeks | 45–240 min | about 9 |

Each sensor and type has its own random stream (from the Scenario seed), so
the faults do not change the other Scenario files.

## 4. Energy meters

Each device has a class 1 meter with a fixed gain error
$g \sim 1 + \mathcal{U}(-0.005, 0.005)$. It adds $g \cdot E$ of every step to a
register and reports the whole Wh the register advanced:
$\lfloor R_k \rfloor - \lfloor R_{k-1} \rfloor$. The reported steps therefore
add up to the true energy within 1 %, although a single step can use less than
1 Wh.

## 5. Seeds and determinism

All random numbers derive from the Scenario seed and the sensor id: the
offsets, each Room's noise process, the meter gains and the faults. The same
Scenario gives the same readings in every run, whatever the order of the Rooms
(UR-SM-09).
