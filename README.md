# EcoTwin

We built a program that runs a building's heating, cooling and ventilation by itself. It is never told how many people are in a room: it works that out and switches things on only where they are needed.

**[Watch it run in your browser](https://berykay.github.io/EcoTwin/)**, nothing to install.

<a href="https://berykay.github.io/EcoTwin/"><picture><source srcset="docs/images/demo-dark.webp" media="(prefers-color-scheme: dark)"><img src="docs/images/demo-light.webp" alt="The floor on Monday at 11:00: on the left the building with 59 people, on the right its digital twin, which guesses 55" width="100%"></picture></a>

1. **The building.** A university floor with seven offices and two classrooms. People come and go.
2. **Sensors** report the temperature and the air of every room. A card reader and the timetable help too.
3. **The digital twin** is a live copy of the floor inside our program. From those reports it guesses who is where.
4. **Commands** go back to the building: heat this room before the class, air that one, switch the empty one off.

**The result:** in one recorded week it used 40% less energy than a fixed 08:00 to 18:00 schedule (143.3 instead of 240.5 kWh), and people were at a comfortable temperature 98% of the time instead of practically always.

## The program

The picture above is simplified. This is the real screen at the same moment:

<picture><source srcset="demo/interface-dark.webp" media="(prefers-color-scheme: dark)"><img src="demo/interface-light.webp" alt="The live floor page: every room with its temperature, the estimated people and the devices that are on" width="100%"></picture>

We made all of it: a simulator that plays the building and its people, because there is no real one to control, the twin that guesses and decides, and this interface.

Built with React and TypeScript, FastAPI, PostgreSQL, MQTT and an XGBoost model for the number of people. Team project for the Digital Twin Systems course at TOBB ETÜ.

## Run it yourself

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with Compose v2 on Linux) and 8 GB of RAM. Everything else comes inside the containers. No account or paid service is needed.

1. Download the project and start it. On Windows, double-clicking `start.cmd` does the second part.

   ```sh
   git clone https://github.com/berykay/EcoTwin.git
   cd EcoTwin
   docker compose up --build -d --wait
   ```

   The first start downloads and builds everything, which takes several minutes, longer on a slow connection.
2. Open http://localhost:5173. The interface starts in Turkish; press **EN** at the top right for English.
3. Sign in at the top right as **Operator**, password `123`.
4. In **Settings**, choose the control mode **Predictive** to repeat the week of the demo. The default is Rule-based.
5. In **Demo / Evaluation**, start a **Baseline run** (a few seconds), then a **Twin run** at 600×. One simulated week takes about 18 minutes. Watch it in **Live floor**.
6. When it ends, **Reports** compares the two runs.

`docker compose down` stops it and keeps the data, `docker compose down -v` also deletes the data. If something does not start, look at `docker compose ps` and `docker compose logs backend`. The ports 5173, 8000, 5433 and 1883 must be free.

> For your own computer only: the passwords are public examples and the message broker has no login. Do not open it to the internet.

## How it works

```
Simulator ── readings, card swipes, clock (MQTT) ──▶ Backend ──▶ PostgreSQL
    ▲                                                   │             │
    └──────────────── commands (MQTT) ──────────────────┘             └── REST ──▶ Interface
```

The simulator and EcoTwin are two separate programs that only talk through messages. Every simulated minute the simulator sends what the sensors read and waits. EcoTwin stores it, guesses how many people are in each room, decides, and sends its commands. Then the next minute starts.

The simulator knows the real number of people, but never sends it. It goes into a separate file that is only used after the run, to check how good the guesses and the comfort were.

EcoTwin has three control modes:

| Mode | What it does |
| --- | --- |
| Manual | Everything on from 08:00 to 18:00 on weekdays, whoever is there. This is the fixed schedule we compare with. |
| Rule-based | Reacts: on when a room is in use, off when it empties, starts to warm a classroom 30 minutes before a class, fresh air when CO₂ passes 900 ppm. |
| Predictive | Acts ahead: learns how long each room takes to warm up and when each professor usually arrives, and airs a room before the CO₂ gets high. |

In every mode the person in the room can overrule it for a while, and the air conditioner never switches more often than every 10 minutes. The choices we made are explained in [control-interpretations.md](docs/contracts/control-interpretations.md) (Turkish).

## Results and limits

The same simulated week three times, with some sensors failing along the way:

| | Fixed schedule | Rule-based | Predictive |
| --- | --- | --- | --- |
| Energy | 240.5 kWh | 126.2 kWh (48% less) | 143.3 kWh (40% less) |
| Comfortable temperature, worst room | 99% of the time | 91% | 94.5% |
| CO₂ within the limit, worst room | 92% | 91% | 92% |

Rule-based saves the most, but a professor arrives in a cold office. Predictive spends a little more to have the room warm in time.

What it does not do well:

- In classrooms its guess is within 2 people about three quarters of the time. Our goal was 80%.
- The building is simulated, so these numbers say nothing certain about a real one.
- The simulator can break sensors, but not air conditioners or the connection.

## Tests

| Part | Command |
| --- | --- |
| Backend | in `backend`: `pip install -r requirements.txt -r ../ml/requirements.txt -r requirements-test.txt`, then `python -m pytest -q`. Tests that need the database are skipped if it is not running. |
| Simulator | in `simulator`: `pip install -r requirements.txt`, then `python -m unittest discover -s tests` |
| Training data | in `data/generation`: `python -m unittest discover -s tests` |
| Occupancy model | in the main folder: `python -m unittest discover -s ml/tests -t .` |
| Interface | in `frontend`: `npm ci`, then `npm run build` and `npm run lint` |

## Where things are

| Folder | Content |
| --- | --- |
| `simulator/` | The simulated building: physics, people, sensors and their faults |
| `backend/` | EcoTwin itself: receives the readings, guesses, decides, warns, compares; also the API and the database |
| `ml/` | The model that guesses the number of people, and its training |
| `frontend/` | The interface, in Turkish and English |
| `demo/` | The browser demo: one recorded week, no server. `record.py` makes it from a twin run and a baseline run |
| `data/` | The simulated week `mock-w46` and the tools for the training data |
| `docs/` | Detailed documents |
| `prototype/` | An early design prototype, not used by the program |

More to read: [pages, API and database](docs/REFERENCE.md) · [how the simulator works](docs/simulator/README.md) · [backend](backend/README.md). In Turkish: [demo guide](docs/DEMO.md) · [occupancy model](ml/README.md) · [test records](docs/VERIFICATION.md) · [message contracts](docs/contracts/README.md).
