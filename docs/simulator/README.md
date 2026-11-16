# Simulator: how the data is made

The simulator stands in for the real floor. Each simulated minute:

```
Scenario (weather, people, windows)  +  devices (rule or twin's Commands)
        │
        ▼
physics: true state of every Room ──────────► Evaluation Log (private, for scoring)
        │
        ▼
sensors: offset + Room's noise process + faults
        │
        ▼
readings over MQTT (IF-01) ──► backend twin ──► database ──► dashboard
```

The true values never leave the simulator except in the Evaluation Log; the twin
works with sensor readings, as it would on a real floor.

| Document | What |
| --- | --- |
| [physics.md](physics.md) | The physical model: heat (two-node RC), CO₂, PM2.5 and humidity mass balances, air conditioner, exact solution per step, parameters |
| [sensors.md](sensors.md) | The sensor model: calibration offset, each Room's Gaussian-process noise, spikes and dropouts from a Poisson process, energy meters |
| [scenarios.md](scenarios.md) | What a Scenario contains and how the mock Scenario is generated |

Related: the message contract [../contracts/simulator-v1.md](../contracts/simulator-v1.md)
and how to run the simulator, [../../simulator/README.md](../../simulator/README.md).
