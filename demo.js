// Plays one recorded week of the floor (week.bin and week.json, made by record.py).
// Left the building: a lit room has its devices on, a dot is a person. Right its digital twin:
// it cannot see anyone, its hollow dots are the people it thinks are there (from the sensors,
// the card reader and the timetable).

const TEXT = {
  en: {
    lead: 'We built a program that runs a building’s heating, cooling and ventilation by itself. It is never told how many people are in a room: it works that out and switches things on only where they are needed.',
    building: '1  The building', buildingSub: 'A dot is a person. Yellow: AC or ventilation is on', wasteSub: 'Yellow: AC or ventilation is on. Striped: for nobody', twin: '3  Its digital twin', twinSub: 'A live copy that guesses who is there', noTwin: 'Without our program', noTwinSub: 'Everything runs from 08:00 to 18:00, needed or not',
    measure: '2  sensors', command: '4  commands', inside: (n) => (n === 1 ? '1 person inside' : n ? `${n} people inside` : 'nobody inside'), guessed: 'is its guess',
    with: 'With EcoTwin', without: 'Without', energy: 'What it saves', why: 'What it just did, and why', plan: 'What the schedule did',
    head: 'Head', headLong: 'Head’s office', office: 'Office', class: 'Classroom', people: (n) => (n === 1 ? '1 person' : n ? `${n} people` : 'nobody'),
    play: 'Play', pause: 'Pause', time: 'Time of the week', on: 'on', standby: 'off', ac: 'Air conditioner', vent: 'Ventilation', wait: 'Nothing to do yet.',
    compare: (room, real, temp, co2, guess) => `${room}: the sensors report <b>${co2} ppm CO₂</b>, the gas people breathe out, and <b>${temp} °C</b>. The twin guesses that <b>${guess}</b> there. Really there: <b>${real}</b>.`,
    is: (n) => (n === 1 ? '1 person is' : n ? `${n} people are` : 'nobody is'),
    alone: (room, real, on) => `${room}: <b>${real}</b> inside, and everything is <b>${on ? 'on' : 'off'}</b>, because the clock says so.`,
    saves: (less, comfort) => `Over the week <b>${less} less energy</b>, and people were at a comfortable temperature ${comfort.on} of the time (without EcoTwin ${comfort.off}).`,
    result: (hours) => `So far it ran ${hours.on} h in empty rooms instead of ${hours.off} h.`,
    near: (x) => `It guesses from the sensors, the card reader at the entrance and the timetable. It is not always right: in a classroom it is at most 2 people off ${x} of the time.`,
    morning: 'Everything on', evening: 'Everything off', morningWhy: 'It is 08:00, whoever is there', eveningWhy: 'It is 18:00, whoever is still there',
    screen: 'The program we built', screenSub: 'Above is a simplified picture. This is the real screen of the same moment, Monday 11:01. We made all of it: the simulated building, the twin that guesses and decides, and this interface.', screenAlt: 'The live floor page of EcoTwin: every room with its temperature, the estimated people and the devices that are on',
    about: 'You are watching a recorded week. The building and its people are simulated, the guesses and decisions are EcoTwin’s own. Team project, TOBB ETÜ Computer Engineering.', other: 'Türkçe',
    reason: { occupied_comfort: 'Someone is there', class_precondition: 'Class starts within 30 minutes', predictive_precondition: 'Warm just in time for the class',
      class_setpoint: 'Class starts within 30 minutes', arrival_precondition: 'They usually arrive soon', card_arrival: 'They just entered the building',
      co2_forecast: 'The air is about to get stuffy', unoccupied_standby: 'Nobody is there', window_open_ac_off: 'The window is open', co2_high: 'The air is getting stuffy',
      co2_low: 'The air is fresh again' },
  },
  tr: {
    lead: 'Bir binanın ısıtma, soğutma ve havalandırmasını kendi kendine yöneten bir program yaptık. Odalarda kaç kişi olduğunu kimse ona söylemiyor: bunu kendisi buluyor ve yalnızca gereken yerleri çalıştırıyor.',
    building: '1  Bina', buildingSub: 'Her nokta bir insan. Sarı: klima ya da havalandırma açık', wasteSub: 'Sarı: klima ya da havalandırma açık. Çizgili: boşuna', twin: '3  Dijital ikizi', twinSub: 'Canlı kopya: kim var, tahmin eder', noTwin: 'Programımız olmadan', noTwinSub: 'Gerekse de gerekmese de 08:00–18:00 her şey açık',
    measure: '2  sensörler', command: '4  komutlar', inside: (n) => (n ? `${n} kişi içeride` : 'kimse yok'), guessed: 'kişi, tahmini',
    with: 'EcoTwin ile', without: 'EcoTwin’siz', energy: 'Ne kazandırıyor', why: 'Az önce ne yaptı, neden', plan: 'Sabit program ne yaptı',
    head: 'Başkan', headLong: 'Başkan odası', office: 'Ofis', class: 'Derslik', people: (n) => (n ? `${n} kişi` : 'kimse yok'),
    play: 'Oynat', pause: 'Duraklat', time: 'Haftanın zamanı', on: 'açık', standby: 'kapalı', ac: 'Klima', vent: 'Havalandırma', wait: 'Henüz yapılacak bir şey yok.',
    compare: (room, real, temp, co2, guess) => `${room}: sensörler <b>${co2} ppm CO₂</b> (insanların soluduğu gaz) ve <b>${temp} °C</b> bildiriyor. İkizin tahmini <b>${guess}</b>, gerçekte <b>${real}</b>.`,
    is: (n) => (n ? `${n} kişi` : 'kimse yok'),
    alone: (room, real, on) => `${room}: içeride <b>${real}</b>, her şey <b>${on ? 'açık' : 'kapalı'}</b>, çünkü saate bakılıyor.`,
    saves: (less, comfort) => `Hafta boyunca <b>${less} daha az enerji</b>. İnsanlar sürenin ${comfort.on} kadarında rahat bir sıcaklıktaydı (EcoTwin’siz ${comfort.off}).`,
    result: (hours) => `Şu ana kadar boş odada ${hours.off} saat yerine ${hours.on} saat çalıştı.`,
    near: (x) => `Sensörlerden, girişteki kart okuyucudan ve ders programından tahmin ediyor. Her zaman doğru değil: Derslikte sürenin ${x} kadarında en çok 2 kişi şaşıyor.`,
    morning: 'Her şey açık', evening: 'Her şey kapalı', morningWhy: 'Saat 08:00, kim var kim yok bakılmaz', eveningWhy: 'Saat 18:00, kim var kim yok bakılmaz',
    screen: 'Yaptığımız program', screenSub: 'Yukarıdaki sadeleştirilmiş bir çizim. Bu ise aynı anın gerçek ekranı, pazartesi 11:01. Hepsini biz yaptık: simülasyon binasını, tahmin edip karar veren ikizi ve bu arayüzü.', screenAlt: 'EcoTwin’in canlı kat sayfası: her odanın sıcaklığı, tahmini kişi sayısı ve açık cihazları',
    about: 'İzlediğin, kaydedilmiş bir hafta. Bina ve insanlar simülasyon, tahminler ve kararlar EcoTwin’in kendisinden. TOBB ETÜ Bilgisayar Mühendisliği ekip projesi.', other: 'English',
    reason: { occupied_comfort: 'İçeride biri var', class_precondition: 'Derse 30 dakikadan az kaldı', predictive_precondition: 'Derse tam zamanında ısınsın diye',
      class_setpoint: 'Derse 30 dakikadan az kaldı', arrival_precondition: 'Genelde bu saatlerde gelir', card_arrival: 'Binaya az önce girdi',
      co2_forecast: 'Hava birazdan ağırlaşacak', unoccupied_standby: 'İçeride kimse yok', window_open_ac_off: 'Pencere açık', co2_high: 'Hava ağırlaşıyor',
      co2_low: 'Hava yeniden temiz' },
  },
};
// The air purifiers switch every few minutes, so they are only part of the energy, not of the picture.
const DAY = 1440, AC = 1, DEVICES = 3, WINDOW = 8, UNKNOWN = 255, $ = (q) => document.querySelector(q);
const load = async (file, tries = 4) => { // a lost connection is tried again, a little later each time
  try { const answer = await fetch(file); if (!answer.ok) throw new Error(`${file}: ${answer.status}`); return await answer.blob(); }
  catch (error) { if (tries <= 1) throw error; await new Promise((done) => setTimeout(done, 1500 / tries)); return load(file, tries - 1); }
};
const [week, bytes] = await Promise.all([load('week.json').then(async (a) => JSON.parse(await a.text())), load('week.bin').then(async (a) => new Uint8Array(await new Response(a.stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()))])
  .catch((error) => { $('.compare').textContent = 'The recorded week could not be loaded. Please reload the page.'; throw error; });
document.body.classList.remove('loading');
const { rooms, steps } = week, count = rooms.length, block = (i) => bytes.subarray(i * steps * count, (i + 1) * steps * count);
const people = block(0), run = { on: { temp: block(1), devices: block(3) }, off: { temp: block(4), devices: block(6) } }, twin = { people: block(7), temp: block(8), co2: block(9) };
for (const side of Object.values(run)) { // minutes an air conditioner ran in a room without people, up to every step
  side.waste = new Uint32Array(steps);
  for (let s = 0, sum = 0; s < steps; s++) { for (let r = 0; r < count; r++) sum += side.devices[s * count + r] & AC && !people[s * count + r] ? 1 : 0; side.waste[s] = sum; }
}

const saved = (name) => { try { return localStorage.getItem(name); } catch { return null; } };
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
let lang = saved('ecotwin.demo.lang') ?? (navigator.language.startsWith('tr') ? 'tr' : 'en'), side = 'on', chosen = 'classroom-1', playing = !still, now = still ? 645 : 460, drawn = -1;
const t = (key) => TEXT[lang][key], number = (x, digits = 0) => new Intl.NumberFormat(lang === 'tr' ? 'tr-TR' : 'en-GB', { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(x);
const percent = (x) => (lang === 'tr' ? `%${number(x)}` : `${number(x)}%`), degrees = (b) => b / 10 + 5;
const date = (s) => new Date(Date.parse(`${week.start}T00:00:00Z`) + s * 60000), clock = (s) => date(s).toISOString().slice(11, 16);
const weekday = (s, style = 'short') => new Intl.DateTimeFormat(lang === 'tr' ? 'tr-TR' : 'en-GB', { weekday: style, timeZone: 'UTC' }).format(date(s));
const name = (id) => (id === 'head-office' ? t('headLong') : `${t(id.startsWith('office') ? 'office' : 'class')} ${id.at(-1)}`);

// ---------- the two floors, in metres: side by side, on a phone one above the other ----------
const PLAN = Object.fromEntries(rooms.map((id) => { const i = +id.at(-1) || 0; return [id, id === 'head-office' ? [0, 0, 6, 5] : id.startsWith('office') ? [2 + i * 4, 0, 4, 5] : [(i - 1) * 10, 7, 10, 8]]; }));
const narrow = matchMedia('(max-width: 860px)'), svg = $('.floors');
const shuffled = Array.from({ length: 40 }, (_, i) => i);
for (let i = 39, seed = 11; i > 0; i--) { seed = seed * 16807 % 2147483647; const j = seed % (i + 1); [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]]; }
const seats = (id, [x, y, w, h]) => (id.startsWith('class') // places in a room, filled in a mixed but fixed order
  ? shuffled.map((i) => [x + w / 2 + (i % 8 - 3.5) * 1.08, y + h * .6 + (Math.floor(i / 8) - 2) * 1.08])
  : [1, 0, 2].map((i) => [x + w / 2 + (i - 1) * 1.05, y + h * .56]));
let parts, face, place;
function build() {
  const phone = narrow.matches, font = phone ? 1.12 : .86, top = phone ? 3.5 : 3.1;
  place = { real: [0, top], twin: phone ? [0, top + 15 + 7.3] : [37, top] };
  const [tx, ty] = place.twin, W = phone ? 30 : 67, H = ty + 15;
  svg.setAttribute('viewBox', `-.15 0 ${W + .3} ${H + .15}`);
  const floor = (which) => { const [dx, dy] = place[which];
    return `<g class="side ${which}"><text class="title" x="${dx}" y="${dy - (phone ? 1.95 : 1.75)}" font-size="${phone ? 1.6 : 1.3}" id="title-${which}"></text><text class="quiet" x="${dx}" y="${dy - .55}" font-size="${phone ? 1.15 : .88}" id="sub-${which}"></text>` + rooms.map((id) => {
      const [x0, y0, w, h] = PLAN[id], x = x0 + dx, y = y0 + dy, big = id.startsWith('class'), box = `x="${x + .1}" y="${y + .1}" width="${w - .2}" height="${h - .2}" rx=".3"`;
      const low = `x="${x + w - .5}" y="${big ? y + .4 + font : y + h - .5}" text-anchor="end" font-size="${font}"`;
      return `<g class="room" data-room="${id}" ${which === 'real' ? 'tabindex="0" role="button"' : ''}><rect class="base" ${box}${which === 'twin' ? ' pointer-events="all"' : ''}/>${which === 'real' ? `<rect class="stripes" ${box} fill="url(#stripes)"/><path class="window" d="M${x + .6} ${y + (big ? h - .1 : .1)}h${w - 1.2}"/>` : ''}
<text class="name" x="${x + .5}" y="${y + .4 + font}" font-size="${font}" font-weight="600"></text><text class="value" ${low}></text>${seats(id, [x, y, w, h]).map(([a, b]) => `<circle class="person" cx="${a.toFixed(2)}" cy="${b.toFixed(2)}" r="${which === 'twin' ? .3 : .36}"/>`).join('')}</g>`; }).join('') + `</g>`; };
  const side = (which) => { const [dx, dy] = place[which]; return `<text class="big" x="${dx + 21}" y="${dy + 10.6}" font-size="3.2" id="big-${which}"></text>` + [0, 1].map((i) => `<text class="quiet" x="${dx + 21.1}" y="${dy + 12.3 + i * (phone ? 1.55 : 1.3)}" font-size="${phone ? 1.15 : .95}" id="note-${which}-${i}"></text>`).join(''); };
  const f = phone ? 1.12 : .88; // the two lanes between them: measurements one way, commands the other
  const lanes = phone ? `<path d="M22 ${top + 15.5}v5.6m-.5 -.6l.5 .6l.5 -.6"/><path d="M23.600 ${top + 21.1}v-5.600m-.5 .6l.5 -.6l.5 .6"/><text class="quiet" x="21.300" y="${top + 18.700}" text-anchor="end" font-size="${f}" id="lane-0"></text><text class="quiet" x="24.300" y="${top + 18.700}" font-size="${f}" id="lane-1"></text>`
    : `<path d="M30.800 ${top + 4.500}h5.400m-.6 -.5l.6 .5l-.6 .5"/><path d="M36.200 ${top + 10}h-5.400m.6 -.5l-.6 .5l.6 .5"/><text class="quiet" x="33.500" y="${top + 3.700}" text-anchor="middle" font-size="${f}" id="lane-0"></text><text class="quiet" x="33.500" y="${top + 9.200}" text-anchor="middle" font-size="${f}" id="lane-1"></text>`;
  svg.innerHTML = `<defs><pattern id="stripes" width="1.1" height="1.1" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width=".4" height="1.1" fill="var(--shade)"/></pattern></defs>${floor('real')}${floor('twin')}${side('real')}<g class="side twin">${side('twin')}</g><g class="link">${lanes}</g><g id="traffic"></g>`;
  parts = {}; for (const which of ['real', 'twin']) parts[which] = rooms.map((id) => { const g = svg.querySelector(`.${which} [data-room="${id}"]`); return { g, name: g.querySelector('.name'), value: g.querySelector('.value'), dots: [...g.querySelectorAll('.person')] }; });
  const by = (id) => svg.querySelector(`#${id}`);
  face = { lanes: [by('lane-0'), by('lane-1')], real: { title: by('title-real'), sub: by('sub-real'), big: by('big-real'), notes: [by('note-real-0'), by('note-real-1')] }, twin: { title: by('title-twin'), sub: by('sub-twin'), big: by('big-twin'), notes: [by('note-twin-0'), by('note-twin-1')] } };
  drawn = -1;
}
const middle = (which, r) => { const [x, y, w, h] = PLAN[rooms[r]], [dx, dy] = place[which]; return [x + dx + w / 2, y + dy + h / 2]; };
function send(kind, r) { // a dot that travels between the same room in the building and in its twin
  const from = middle(kind === 'measure' ? 'real' : 'twin', r), to = middle(kind === 'measure' ? 'twin' : 'real', r), dot = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
  dot.setAttribute('class', kind); dot.setAttribute('r', kind === 'measure' ? .16 : .55); $('#traffic').append(dot);
  dot.animate([{ transform: `translate(${from[0]}px, ${from[1]}px)`, opacity: 0 }, { opacity: 1, offset: .15 }, { opacity: 1, offset: .85 }, { transform: `translate(${to[0]}px, ${to[1]}px)`, opacity: 0 }], { duration: kind === 'measure' ? 1500 : 800, easing: 'ease-in-out' }).onfinish = () => dot.remove();
}

function say() { // everything that depends on the language or on the side
  const on = side === 'on'; document.documentElement.lang = lang; document.body.classList.toggle('off', !on);
  document.querySelectorAll('[data-t]').forEach((e) => { e.textContent = t(e.dataset.t); }); $('[data-alt]').alt = t($('[data-alt]').dataset.alt);
  document.querySelectorAll('[data-side]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.side === side)));
  face.real.title.textContent = on ? t('building') : t('building').slice(3); face.real.sub.textContent = t(on ? 'buildingSub' : 'wasteSub'); face.twin.title.textContent = t(on ? 'twin' : 'noTwin'); face.twin.sub.textContent = t(on ? 'twinSub' : 'noTwinSub');
  face.lanes[0].textContent = t('measure'); face.lanes[1].textContent = t('command'); svg.setAttribute('aria-label', `${t('building')}, ${t('twin')}`); $('#saves').innerHTML = t('saves')(percent(100 * (1 - week.energy_wh.on.at(-1) / week.energy_wh.off.at(-1))), { on: percent(week.comfort_pct.on), off: percent(week.comfort_pct.off) });
  $('#log-title').textContent = t(on ? 'why' : 'plan'); $('#language').textContent = t('other'); $('#near').textContent = t('near')(percent(week.near_pct));
  $('.days').innerHTML = Array.from({ length: Math.round(steps / DAY) }, (_, d) => `<span>${weekday(d * DAY)}</span>`).join('');
  slider.setAttribute('aria-label', t('time')); $('#traffic').replaceChildren(); drawn = -1; draw();
}

const slider = $('input[type=range]'), log = $('.log'); slider.max = steps - 1;
const upTo = (s) => { let low = 0, high = week.decisions.length; while (low < high) { const mid = (low + high) >> 1; if (week.decisions[mid][0] <= s) low = mid + 1; else high = mid; } return low; };
function entries(s) { // the last four things that were switched
  if (side === 'on') { const end = upTo(s); return week.decisions.slice(Math.max(0, end - 4), end).reverse().map(([at, room, device, on, why]) => [at, `${name(rooms[room])}: ${t(device)} ${t(on ? 'on' : 'standby')}`, t('reason')[why] ?? '']); }
  const list = []; for (let d = 0; d < 5; d++) list.push([d * DAY + 480, t('morning'), t('morningWhy')], [d * DAY + 1080, t('evening'), t('eveningWhy')]);
  return list.filter(([at]) => at <= s).slice(-4).reverse();
}
let shownLog = '';
function draw() {
  const s = Math.min(steps - 1, Math.floor(now)); if (s === drawn) return; drawn = s;
  const data = run[side], row = s * count, on = side === 'on'; let inside = 0, guessed = 0;
  rooms.forEach((id, r) => { const n = people[row + r], devices = data.devices[row + r], runs = (devices & DEVICES) > 0, guess = twin.people[row + r], known = on && guess !== UNKNOWN; inside += n; if (known) guessed += guess;
    const label = narrow.matches && id.startsWith('office') ? id.at(-1) : id === 'head-office' ? t('head') : name(id);
    for (const which of ['real', 'twin']) { const p = parts[which][r], real = which === 'real', shown = real ? n : known ? guess : 0; p.name.textContent = label; p.g.classList.toggle('chosen', id === chosen && (real || on));
      p.g.classList.toggle('lit', runs && (real || on)); if (real) { p.g.classList.toggle('waste', runs && !n); p.g.classList.toggle('open', (devices & WINDOW) > 0); }
      p.value.textContent = real ? `${number(degrees(data.temp[row + r]))}°` : on && twin.co2[row + r] !== UNKNOWN ? (id.startsWith('class') && !narrow.matches ? `${number(twin.co2[row + r] * 10)} ppm` : `${number(degrees(twin.temp[row + r]))}°`) : '';
      p.dots.forEach((dot, i) => dot.classList.toggle('in', i < shown)); }
    parts.real[r].g.setAttribute('aria-label', `${name(id)}: ${t('people')(n)}, ${t(runs ? 'on' : 'standby')}`); });
  face.real.big.textContent = clock(s); face.real.notes[0].textContent = weekday(s, 'long'); face.real.notes[1].textContent = t('inside')(inside);
  face.twin.big.textContent = on ? `≈${guessed}` : ''; face.twin.notes[0].textContent = on ? t('guessed') : '';
  const i = rooms.indexOf(chosen), guess = twin.people[row + i], real = t('people')(people[row + i]);
  $('.compare').innerHTML = !on ? t('alone')(name(chosen), real, (data.devices[row + i] & DEVICES) > 0) : guess === UNKNOWN ? '' : t('compare')(name(chosen), real, number(degrees(twin.temp[row + i]), 1), number(twin.co2[row + i] * 10), t('is')(guess));
  const most = week.energy_wh.off.at(-1);
  for (const key of ['on', 'off']) { $(`#kwh-${key}`).textContent = `${number(week.energy_wh[key][s] / 1000, 1)} kWh`; $(`#bar-${key}`).style.width = `${week.energy_wh[key][s] / most * 100}%`; }
  $('#result').textContent = t('result')({ on: number(run.on.waste[s] / 60), off: number(run.off.waste[s] / 60) });
  slider.value = s; slider.style.setProperty('--at', `${s / (steps - 1) * 100}%`); slider.setAttribute('aria-valuetext', `${weekday(s, 'long')} ${clock(s)}`);
  const html = entries(s).map(([at, what, why]) => `<li><time>${weekday(at)} ${clock(at)}</time><span><b>${what}</b><small>${why}</small></span></li>`).join('') || `<li class="none">${t('wait')}</li>`;
  if (html !== shownLog) log.innerHTML = shownLog = html;
}

// ---------- time ----------
const SPEED = 18; // simulated minutes per second; nights and the weekend pass much faster
const pace = (s) => { const d = Math.floor(s / DAY) % 7, m = s % DAY; return d > 4 ? 400 : m < 450 || m > 1140 ? 260 : SPEED; };
function press(value) { playing = value; const b = $('.play'); b.setAttribute('aria-label', t(playing ? 'pause' : 'play')); b.querySelector('path').setAttribute('d', playing ? 'M3 2h4v14H3zM11 2h4v14h-4z' : 'M4 1.500 16 9 4 16.500z'); }
let last = performance.now(), nextMeasure = 0, turn = 0;
function frame(time) { const passed = Math.min(.1, (time - last) / 1000); last = time;
  if (playing) { const before = Math.floor(now), calm = pace(now) === SPEED; now += pace(now) * passed;
    if (now >= steps - 1) { now = steps - 1; press(false); }
    if (side === 'on' && calm && !still) {
      for (let k = upTo(before), end = Math.min(upTo(Math.floor(now)), k + 6); k < end; k++) send(`command${week.decisions[k][3] ? '' : ' stop'}`, week.decisions[k][1]);
      if (time > nextMeasure) { nextMeasure = time + 170; send('measure', turn = (turn + 4) % count); }
    }
    draw(); }
  requestAnimationFrame(frame); }

document.querySelectorAll('[data-side]').forEach((b) => b.addEventListener('click', () => { side = b.dataset.side; say(); }));
$('.play').addEventListener('click', () => { if (!playing && now >= steps - 1) now = 450; press(!playing); });
slider.addEventListener('input', () => { now = +slider.value; draw(); });
$('#language').addEventListener('click', () => { lang = lang === 'tr' ? 'en' : 'tr'; try { localStorage.setItem('ecotwin.demo.lang', lang); } catch { /* not remembered */ } say(); press(playing); });
const choose = (e) => { const id = e.target.closest('.room')?.dataset.room; if (!id) return; chosen = id; drawn = -1; draw(); };
svg.addEventListener('click', choose); svg.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); choose(e); } });
narrow.addEventListener('change', () => { build(); say(); });
build(); say(); press(playing); requestAnimationFrame(frame);
window.demo = { go(s, which = side) { press(false); now = s; side = which; say(); }, steps }; // for checks from the console
