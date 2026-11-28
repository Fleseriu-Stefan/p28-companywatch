const params = new URLSearchParams(location.search);
const screens = { start: 'Caută firme', results: 'Rezultatele căutării', company: 'Profilul firmei' };
const screen = Object.hasOwn(screens, params.get('screen')) ? params.get('screen') : 'start';
const state = params.get('state') || 'success';
const query = (params.get('q') || '').trim();
const filters = [
  ['form', 'Formă juridică', ['SRL', 'SA', 'SNC']],
  ['county', 'Județ', ['Brașov', 'București', 'Iași', 'Ilfov', 'Prahova']],
  ['locality', 'Localitate', ['Municipiul Brașov', 'Sectorul 2', 'Hlincea', 'Voluntari', 'Sectorul 4']],
];
const filterValues = Object.fromEntries(filters.map(([key]) => [key, params.get(key) || '']));
const icons = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m16 16 4 4"/>',
  history: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  diff: '<path d="M4 7h16l-4-4M20 17H4l4 4"/>',
  chart: '<path d="M4 20V10m6 10V4m6 16v-7m6 7H2"/>',
  saved: '<path d="M6 3h12v18l-6-4-6 4z"/>',
  code: '<path d="m8 8-4 4 4 4m8-8 4 4-4 4"/>',
  quality: '<path d="m12 2 8 4v6c0 5-4 8-8 10-4-2-8-5-8-10V6z"/><path d="m8 12 3 3 5-6"/>',
  schema: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M10 9v12"/>',
  access: '<circle cx="8" cy="10" r="4"/><path d="m11 13 8 8m-2-2 3-3m-6 0 2-2"/>',
  theme: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  next: '<path d="m9 6 6 6-6 6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  place: '<path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2"/>',
  edit: '<path d="m4 16 12-12 4 4L8 20H4z"/>',
};
function icon(name, extra = '') {
  return `<svg class="icon ${extra}" viewBox="0 0 24 24" aria-hidden="true">${icons[name]}</svg>`;
}
function escapeText(value) {
  return String(value).replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);
}
function link(target, extras = {}) {
  const next = new URLSearchParams(params);
  for (const key of ['screen', 'state', 'company', 'page']) next.delete(key);
  next.set('screen', target);
  for (const [key, value] of Object.entries(extras)) next.set(key, value);
  return `?${escapeText(next.toString())}`;
}

const examples = [
  ['Adom Creativ S.R.L.', '22882063', 'București', 'Localitate nouă', 'Sectorul 2'],
  ['Albi Car SRL', '37666173', 'Iași', 'Localitate nouă', 'Hlincea'],
  ['Anna Beautiful Centers S.R.L.', '51443363', 'Ilfov', 'Județ și localitate noi', 'Voluntari'],
  ['Beamline Production S.R.L.', '52490622', 'București', 'Localitate nouă', 'Sectorul 4'],
  ['Unframed S.R.L.', '45293784', 'Prahova', 'Denumire nouă, fostă Carpat Imob Tur', 'Unframed S.R.L.'],
  ['Sentinel One Security S.R.L.', '50629610', 'Brașov', 'Județ nou', 'Brașov'],
];
const extraExamples = [
  ['Furnizor exemplu S.R.L.', '100050', 'Brașov', 'Localitate nouă', 'Municipiul Brașov'],
  ['Servicii exemplu S.R.L.', '100051', 'Iași', 'Localitate nouă', 'Hlincea'],
];
const changeExamples = {
  added: [['Furnizor exemplu S.R.L.', '100050', 'Brașov', 'Prezentă în ediția curentă', 'Municipiul Brașov']],
  removed: [['Servicii exemplu S.R.L.', '100051', 'Iași', 'Absentă în ediția curentă', 'Hlincea']],
};
const longName = 'Compania Exemplu pentru Servicii de Consultanță, Cercetare și Dezvoltare Regională S.R.L.';
const companies = state === 'long-text'
  ? [[longName, '100049', 'Brașov', 'Denumire nouă, fostă Societatea de Consultanță și Dezvoltare Regională', longName], ...examples]
  : examples;
const selected = [...companies, ...extraExamples].find(row => row[1] === params.get('company'))
  || companies.at(state === 'long-text' ? 0 : -1);
const [companyName, companyCui, companyCounty] = selected;
const currentEdition = '04.11.2026';
const previousEdition = '19.10.2026';
const sourceDoc = '../../../../DATA.md';
const apiDocs = 'https://companywatch-sf.austriaeast.cloudapp.azure.com/docs';
const main = document.querySelector('main');
const header = document.querySelector('#header');
const login = document.querySelector('#login');
const root = document.documentElement;
const requestedTheme = params.get('theme');
root.dataset.theme = requestedTheme === 'dark' || requestedTheme === 'light' ? requestedTheme
  : localStorage.getItem('draft2-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
document.title = `${screens[screen]} · CompanyWatch`;
main.className = screen;

function searchForm(compact = false) {
  const kind = compact ? 'compact' : 'main';
  return `<form class="search ${compact ? '' : 'big'}" role="search" method="get">
    <input type="hidden" name="screen" value="results">
    <input type="hidden" name="theme" value="${root.dataset.theme}">
    <label class="sr-only" for="search-${kind}">Denumire sau CUI</label>
    <input type="search" id="search-${kind}" name="q" value="${escapeText(query || (state === 'long-text' && screen === 'start' ? longName : ''))}" placeholder="Denumire sau CUI${compact ? '' : ', de exemplu 50629610'}">
    <button type="submit" class="primary">${compact ? 'Caută' : 'Caută în registru'}</button>
  </form>`;
}
function shell() {
  const role = sessionStorage.getItem('draft2-role');
  const signedIn = role === 'curator' || role === 'admin';
  login.querySelector('#login-title').textContent = signedIn ? 'Contul meu' : 'Autentificare';
  login.querySelector('[data-sign-in]').hidden = signedIn;
  login.querySelector('[data-account]').hidden = !signedIn;
  header.innerHTML = `<div class="header-inner">
    <a class="brand" href="${link('start')}" aria-label="CompanyWatch, pagina de start"><span class="brand-mark" aria-hidden="true"></span><span class="brand-name">CompanyWatch</span></a>
    ${screen !== 'start' ? searchForm(true) : ''}
    <button class="theme" type="button" data-theme-toggle aria-label="Temă întunecată" aria-pressed="${root.dataset.theme === 'dark'}">${icon('theme')}</button>
    <button type="button" data-login>${signedIn ? 'Contul meu' : 'Autentificare'}</button>
  </div>`;
  const navItem = (label, symbol, url, current = false) => url
    ? `<a href="${url}"${current ? ' aria-current="page"' : ''}>${icon(symbol)}${label}</a>`
    : `<span class="pending" role="link" aria-disabled="true">${icon(symbol)}<span>${label}</span><small>în curând</small></span>`;
  document.querySelector('nav').innerHTML = `
    <p>Companii</p>
    ${navItem('Caută firme', 'search', link('start'), !location.hash.startsWith('#istoric'))}
    ${navItem('Istoric observat', 'history', `${link('company', { company: companyCui })}#istoric`, location.hash === '#istoric')}
    <p>Date ONRC</p>
    ${navItem('Compară ediții', 'diff', link('results', { change: 'modified' }))}
    ${navItem('Analiză', 'chart')}
    ${navItem('Vizualizări salvate', 'saved')}
    <p>Resurse</p>
    ${navItem('API și surse', 'code', apiDocs)}
    ${signedIn ? `<p>Administrare</p>
      ${navItem('Calitate', 'quality')}${navItem('Schemă', 'schema')}${role === 'admin' ? navItem('Acces', 'access') : ''}` : ''}
    <span class="edition"><strong>Ediția curentă</strong>4 noiembrie 2026, 120.163 firme</span>`;
}

function filterControls() {
  return `<div class="filters">${filters.map(([key, label, values]) => `<label>${label}
    <select data-filter="${key}" name="${key}"><option value="">Toate</option>${values.map(value =>
      `<option${filterValues[key] === value ? ' selected' : ''}>${value}</option>`).join('')}</select>
  </label>`).join('')}</div>`;
}
function notice(kind, subject) {
  if (kind === 'empty') return `<div class="panel notice" role="status">
    <h3>${subject.empty}</h3><p class="muted">${subject.help}</p>
    <a class="button" href="${link(subject.reset)}">Revino la căutare</a>
  </div>`;
  if (kind === 'error') return `<div class="panel notice error" role="alert">
    <h3>Încărcarea a eșuat</h3><p class="muted">${subject.error}</p>
    <a class="button" href="${link(screen, screen === 'company' ? { company: companyCui } : {})}">Încearcă din nou</a>
  </div>`;
  return `<div class="panel notice" role="status" aria-busy="true"><h3>Se încarcă…</h3>
    <p class="muted">${subject.loading}</p>
    <div class="skeleton" aria-hidden="true"><span></span><span></span><span></span></div>
  </div>`;
}
function isPending() {
  return ['empty', 'loading', 'error'].includes(state);
}
function start() {
  return `<section class="hero">
    <h1>Verifică o firmă înainte să semnezi cu ea.</h1>
    <p class="muted">Caută în exporturile oficiale ale Registrului Comerțului și vezi dacă firma și-a schimbat numele, sediul sau a dispărut între ediții.</p>
    ${searchForm()}
    <div class="flow chips"><span class="muted">Arată doar:</span>
      <button type="button" class="chip" data-change="modified" aria-pressed="false">Firmele modificate între ediții</button>
      <button type="button" class="chip" data-change="added" aria-pressed="false">Firmele apărute</button>
      <button type="button" class="chip" data-change="removed" aria-pressed="false">Firmele dispărute</button>
    </div>
    <details><summary>Filtre avansate</summary>${filterControls()}</details>
  </section>
  <section class="summary-grid">
    <div><h2>Ce s-a schimbat în ultimul export</h2>
      <p class="muted">Comparăm fiecare ediție ONRC cu cea dinainte, firmă cu firmă.</p>
      <a class="button" href="${link('results', { change: 'modified' })}">Vezi toate modificările</a></div>
    ${isPending() ? notice(state, { empty: 'Nu sunt ediții de comparat', help: 'Rezumatul apare când sunt disponibile două ediții.', reset: 'start', error: 'Rezumatul ultimului export nu este disponibil.', loading: 'Pregătim rezumatul edițiilor.' })
      : `<div class="bars" role="status">
        <div><div class="flow between"><span>${state === 'long-text' ? 'Ediția din 19 octombrie 2026 a Registrului Național al Comerțului' : 'Ediția din 19 octombrie'}</span><b>120.000 firme</b></div><div class="track" aria-hidden="true"><div class="bar previous"></div></div></div>
        <div><div class="flow between"><span>Ediția din 4 noiembrie</span><b>120.163 firme</b></div><div class="track" aria-hidden="true"><div class="bar"></div></div></div>
        <div class="flow totals"><span><b class="added">+913</b> apărute</span><span><b class="removed">−750</b> dispărute</span><span><b class="changed">20</b> modificate</span></div>
      </div>`}
  </section>`;
}
function resultRow([name, cui, county, change, value]) {
  return `<a class="result" href="${link('company', { company: cui, ...(state === 'long-text' ? { state } : {}) })}">
    <span><span class="result-name">${name}</span><small>CUI ${cui} · SRL</small></span>
    <span class="muted">${county}</span>
    <span class="change-note"><small>${change}</small><span class="new-value">${icon(change.startsWith('Denumire') ? 'edit' : 'place')}${value}</span></span>
    ${icon('next', 'go')}
  </a>`;
}
function results() {
  const changeLabels = { modified: 'Modificate între ediții', added: 'Apărute', removed: 'Dispărute' };
  const requestedChange = params.get('change') ?? (query ? '' : 'modified');
  const change = Object.hasOwn(changeLabels, requestedChange) ? requestedChange : '';
  const label = changeLabels[change];
  const sourceRows = Object.hasOwn(changeExamples, change) ? changeExamples[change] : companies;
  let rows = query ? sourceRows.filter(row => /^\d+$/.test(query)
    ? row[1] === query : row[0].toLocaleLowerCase('ro').includes(query.toLocaleLowerCase('ro'))) : [...sourceRows];
  rows = rows.filter(row => (!filterValues.form || filterValues.form === 'SRL')
    && (!filterValues.county || filterValues.county === row[2])
    && (!filterValues.locality || filterValues.locality === row[4]));
  if (!query && change === 'modified' && !Object.values(filterValues).some(Boolean) && params.get('page') === '2') rows.push(...extraExamples);
  if (params.get('sort') === 'cui') rows.sort((a, b) => Number(a[1]) - Number(b[1]));
  if (params.get('sort') === 'cui-desc') rows.sort((a, b) => Number(b[1]) - Number(a[1]));
  const filtered = query || Object.values(filterValues).some(Boolean);
  const total = !filtered && change === 'modified' ? 20 : rows.length;
  const currentState = !isPending() && !rows.length ? 'empty' : state;
  const title = !filtered && change === 'modified' ? '20 de firme modificate' : 'Rezultatele căutării';
  const list = ['empty', 'error', 'loading'].includes(currentState)
    ? notice(currentState, { empty: 'Nicio firmă găsită', help: 'Încearcă o altă denumire, un CUI sau alte filtre.', reset: 'start', error: 'Rezultatele căutării nu sunt disponibile.', loading: 'Pregătim rezultatele căutării.' })
    : `<div class="panel result-panel">${rows.map(resultRow).join('')}</div>
      <div class="flow between pager"><small role="status">Afișate ${rows.length} din ${total}</small>
      ${total > rows.length && !params.has('page') ? `<a class="button" href="${link('results', { page: '2' })}">Încarcă următoarele</a>` : ''}</div>`;
  return `<section>
    <div class="flow results-head"><div><h1>${title}</h1>
      <p class="muted">Între exporturile ONRC din 19 octombrie și 4 noiembrie 2026.</p></div>
    <div class="flow"><label class="flow"><small>Sortează</small><select data-sort>
      <option value="name">Denumire, A–Z</option><option value="cui"${params.get('sort') === 'cui' ? ' selected' : ''}>CUI, crescător</option><option value="cui-desc"${params.get('sort') === 'cui-desc' ? ' selected' : ''}>CUI, descrescător</option>
    </select></label><button type="button" data-export="CSV">Exportă CSV</button><button type="button" data-export="XLSX">Exportă XLSX</button></div></div>
    <div class="flow">${label ? `<a class="button chip" href="${link('results', { change: '' })}" aria-label="Elimină filtrul: ${label}">${label} ×</a>` : ''}</div>
    <details${Object.values(filterValues).some(Boolean) ? ' open' : ''}><summary>Adaugă filtru</summary>${filterControls()}</details>
    ${list}<p class="muted" data-feedback role="status"></p>
  </section>`;
}

function company() {
  const tableHeader = `<thead><tr><th scope="col">Câmp</th><th scope="col">${previousEdition}</th><th scope="col">${currentEdition}</th></tr></thead>`;
  const [previousCounty, currentCounty, previousPlace, currentPlace] = companyCui === '50629610'
    ? ['București', 'Brașov', 'Sectorul 6', 'Municipiul Brașov']
    : ['Indisponibil', companyCounty, 'Indisponibil', selected[4]];
  const countyLabel = state === 'long-text' ? 'Localitate nouă cu denumire extinsă pentru verificarea textului' : currentPlace;
  const referenceCompany = companyCui === '50629610';
  const registrationNumber = referenceCompany ? 'J2024026858001' : 'Indisponibil';
  const euid = referenceCompany ? 'ROONRC.J2024026858001' : 'Indisponibil';
  const compare = isPending() ? notice(state, { empty: 'Comparația nu este disponibilă', help: 'Alege o companie și două ediții publicate.', reset: 'results', error: 'Comparația edițiilor nu s-a încărcat.', loading: 'Comparăm cele două ediții.' })
    : `<div class="panel">
      <table class="comparison">${tableHeader}<tbody>
        <tr><th scope="row">Județ</th><td class="old-value">${previousCounty}</td><td><span class="new-value">${icon('place')}${currentCounty}</span></td></tr>
        <tr><th scope="row">Localitate</th><td class="old-value">${previousPlace}</td><td><span class="new-value late">${icon('place')}${countyLabel}</span></td></tr>
      </tbody></table>
      <div class="fold" id="unchanged" inert><div><table class="comparison" aria-label="Câmpuri neschimbate"><tbody>
        <tr><th scope="row">Denumire</th><td>${companyName}</td><td>Neschimbată</td></tr>
        <tr><th scope="row">CUI</th><td>${companyCui}</td><td>Neschimbat</td></tr>
        <tr><th scope="row">Formă juridică</th><td>SRL</td><td>Neschimbată</td></tr>
      </tbody></table></div></div>
      <button type="button" class="flow toggle" aria-expanded="false" aria-controls="unchanged" data-fold><span>Arată și câmpurile neschimbate</span>${icon('down')}</button>
    </div>`;
  return `<a class="back" href="${link('results')}">‹ Înapoi la rezultate</a>
    <section class="flow between company-head">
      <div><span class="stamp added"><span class="dot" aria-hidden="true"></span>Prezentă în ediția din 4 noiembrie</span>
        <h1>${companyName}</h1><div class="flow muted company-meta"><span>CUI <b>${companyCui}</b></span>
        <span>Nr. înmatriculare <b>${registrationNumber}</b></span><span>Formă juridică <b>SRL</b></span></div>
        <small><a href="${sourceDoc}">Sursa ONRC</a> · ${currentEdition}</small>
      </div>
      <div class="flow"><button type="button" data-export="CSV">Exportă CSV</button><button type="button" data-export="XLSX">Exportă XLSX</button></div>
    </section>
    <div class="company-columns">
      <div><section><h2>Ce s-a schimbat</h2><p class="muted">Compară câmpurile observate în cele două exporturi ONRC.</p>
        <div class="flow pair">
          <label>Ediția anterioară <select data-edition><option>${previousEdition}</option><option>${currentEdition}</option></select></label>
          <span aria-hidden="true">→</span>
          <label>Ediția curentă <select data-edition><option>${currentEdition}</option><option>${previousEdition}</option></select></label>
        </div><div id="comparison-content">${compare}</div><p class="muted" data-feedback role="status"></p>
      </section>
      <section class="history" id="istoric">
        <h2>Unde era firma la o anumită dată</h2>
        <p class="muted">Alege o dată. Răspunsul folosește ultima ediție publicată până la acea dată.</p>
        <div class="timeline" data-old="${previousCounty}, ${previousPlace}" data-new="${currentCounty}, ${currentPlace}">
          <span class="axis" aria-hidden="true"></span>
          <span class="date-point first" aria-hidden="true">19 oct.</span>
          <span class="date-point last" aria-hidden="true">4 nov.</span>
          <span class="pin" aria-hidden="true"></span>
          <input type="range" min="0" max="50" value="25" aria-label="Alege data observației">
        </div>
        <div id="observation" aria-live="polite"></div>
      </section></div>
      <aside class="general"><h3>Date generale</h3><dl>
        <dt>Sediu</dt><dd>${currentPlace}, ${currentCounty}</dd><dt>Data înmatriculării</dt><dd>${referenceCompany ? '01.10.2024' : 'Indisponibil'}</dd>
        <dt>Formă juridică</dt><dd>SRL</dd><dt>EUID</dt><dd>${euid}</dd>
      </dl><h3>De unde vin datele</h3><p class="muted"><a href="${sourceDoc}">Registrul ONRC, fișierul OD_FIRME.CSV</a><br>
        Publicat pe data.gov.ro sub licența CC BY 4.0. Ediția afișată este din 4 noiembrie 2026.</p></aside>
    </div>`;
}
function updateHistory(input) {
  const track = input.parentElement;
  const offset = Number(input.value);
  const date = new Date(Date.UTC(2026, 9, 1 + offset));
  const dateLabel = new Intl.DateTimeFormat('ro', { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(date);
  const pin = track.querySelector('.pin');
  pin.style.left = `clamp(24px, ${offset * 2}%, calc(100% - 24px))`;
  pin.textContent = dateLabel;
  input.setAttribute('aria-valuetext', dateLabel);
  const unavailable = offset < 18 || state === 'empty';
  const current = offset >= 34;
  const observation = document.querySelector('#observation');
  if (['loading', 'error'].includes(state)) {
    observation.innerHTML = notice(state, { error: 'Istoricul nu s-a încărcat.', loading: 'Căutăm ediția potrivită datei.' });
    return;
  }
  const place = unavailable ? 'Fără date pentru această perioadă' : current ? track.dataset.new : track.dataset.old;
  const edition = current ? currentEdition : previousEdition;
  const detail = unavailable ? 'Prima ediție disponibilă este din 19.10.2026.'
    : `Valabil din ${edition}${current ? ', ediția curentă' : ` până la ${currentEdition} (exclusiv)`}. <a href="${sourceDoc}">Sursa ONRC · ${edition}</a>.`;
  observation.innerHTML = `<div class="panel observation"><h3>${place}</h3>
    <span class="badge${unavailable ? ' unavailable' : ''}">${unavailable ? 'Indisponibil' : 'Observat'}</span><p class="muted">${detail}</p>
  </div>`;
}

shell();
main.innerHTML = { start, results, company }[screen]();
const timeline = document.querySelector('.timeline input');
if (timeline) {
  updateHistory(timeline);
  timeline.addEventListener('input', () => updateHistory(timeline));
}
if (location.hash === '#istoric') requestAnimationFrame(() => document.querySelector('#istoric')?.scrollIntoView());

document.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button) return;
  if (button.hasAttribute('data-theme-toggle')) {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    localStorage.setItem('draft2-theme', root.dataset.theme);
    params.set('theme', root.dataset.theme);
    history.replaceState(null, '', `?${params}${location.hash}`);
    button.setAttribute('aria-pressed', String(root.dataset.theme === 'dark'));
    for (const input of document.querySelectorAll('input[name="theme"]')) input.value = root.dataset.theme;
    for (const link of document.querySelectorAll('a[href^="?"]')) {
      const target = new URL(link.href);
      target.searchParams.set('theme', root.dataset.theme);
      link.href = target.href;
    }
  }
  if (button.hasAttribute('data-login')) {
    login.returnValue = '';
    login.showModal();
  }
  if (button.hasAttribute('data-fold')) {
    const open = button.getAttribute('aria-expanded') !== 'true';
    const fold = document.querySelector('#unchanged');
    fold.classList.toggle('open', open);
    fold.inert = !open;
    button.setAttribute('aria-expanded', String(open));
    button.firstElementChild.textContent = open ? 'Ascunde câmpurile neschimbate' : 'Arată și câmpurile neschimbate';
  }
  if (button.dataset.change) {
    const selectedChip = button.getAttribute('aria-pressed') === 'true';
    for (const chip of document.querySelectorAll('[data-change]')) chip.setAttribute('aria-pressed', String(chip === button && !selectedChip));
  }
  if (button.dataset.export) {
    document.querySelector('[data-feedback]').textContent = `Format selectat: ${button.dataset.export}.`;
  }
});
login.addEventListener('close', () => {
  if (['admin', 'curator'].includes(login.returnValue)) {
    sessionStorage.setItem('draft2-role', login.returnValue);
  } else if (login.returnValue === 'logout') {
    sessionStorage.removeItem('draft2-role');
  } else {
    return;
  }
  shell();
  header.querySelector('[data-login]').focus();
});
document.addEventListener('submit', event => {
  if (event.target.classList.contains('big')) {
    event.preventDefault();
    const selection = new URLSearchParams(new FormData(event.target));
    for (const item of document.querySelectorAll('[data-filter]')) if (item.value) selection.set(item.name, item.value);
    const chip = document.querySelector('[data-change][aria-pressed="true"]');
    if (chip) selection.set('change', chip.dataset.change);
    location.search = selection.toString();
  }
});
document.addEventListener('change', event => {
  const input = event.target;
  if (screen === 'results' && (input.dataset.filter || input.hasAttribute('data-sort'))) {
    const settings = new URLSearchParams(params);
    settings.delete('page');
    settings.set(input.dataset.filter || 'sort', input.value);
    location.search = settings.toString();
  }
  if (input.hasAttribute('data-edition')) {
    const [oldEdition, newEdition] = document.querySelectorAll('[data-edition]');
    const details = document.querySelector('#comparison-content');
    const invalid = oldEdition.value !== previousEdition || newEdition.value !== currentEdition;
    details.hidden = invalid;
    document.querySelector('[data-feedback]').textContent = invalid ? 'Alege ediția mai veche în primul câmp.' : '';
  }
});
