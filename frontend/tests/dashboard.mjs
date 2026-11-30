import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';

const [base, tools, captures] = process.argv.slice(2);
assert(base && tools, 'Pass the Caddy URL and browser tools directory.');
const require = createRequire(resolve(tools, 'package.json'));
const { chromium } = require('playwright-core');
const { default: bundled } = require('@sparticuz/chromium');
const browser = await chromium.launch({ executablePath: await bundled.executablePath(), args: bundled.args });
const oldId = '00000000-0000-0000-0000-000000000001';
const newId = '00000000-0000-0000-0000-000000000002';
const euid = 'ROONRC.J01/1/2020';
const removedEuid = 'ROONRC.J01/30/2020';
const oldDate = '2026-10-19';
const newDate = '2026-11-04';
const source = { url: 'https://example.test/onrc', license: 'CC BY 4.0' };
const editions = [
  { version_id: oldId, edition: oldDate, source, counts: { accepted_records: 120000 }, current: false },
  { version_id: newId, edition: newDate, source, counts: { accepted_records: 120001 }, current: true },
];
const company = {
  euid, name: 'Compania sintetică S.R.L.', cui: '42', registration: 'J01/1/2020',
  registration_date: '2020-01-10', legal_form: 'SRL', county: 'Brașov', locality: 'Municipiul Brașov',
};
const previous = { ...company, county: 'București', locality: 'Sectorul 6' };
const resultPath = '/rezultate';
const savedViewsPath = '/vizualizari';
const visitsPath = '/vizitate';
const dataPath = '/despre-date';
const companyPath = '/firma/' + encodeURIComponent(euid);

try {
  const page = await browser.newPage({ locale: 'ro-RO', reducedMotion: 'reduce' });
  async function captureSavedViewState(name, locator) {
    if (!captures) return;
    for (const width of [360, 768, 1440]) {
      const directory = resolve(captures, String(width));
      await mkdir(directory, { recursive: true });
      await page.setViewportSize({ width, height: 950 });
      for (const theme of ['light', 'dark']) {
        await page.evaluate(theme => { document.documentElement.dataset.theme = theme; }, theme);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
        const path = resolve(directory, `${name}.${theme}.png`);
        if (locator) await locator.screenshot({ path, animations: 'disabled' });
        else await page.screenshot({ path, animations: 'disabled', fullPage: name !== 'sign-in' });
      }
    }
  }
  const errors = [];
  const requests = [];
  let state = 'success';
  let signedIn = false;
  let operator = { email: 'curator@example.test', role: 'curator' };
  let sourceCheckErrors = false;
  let saved;
  let savedAnalysis;
  let visits = [];
  let visitState = 'success';
  const slug = '1a2b3c4d5e6f';
  const analysisSlug = 'abcdef012345';
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/api/')) requests.push(new URL(request.url()));
  });
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith('/auth/login')) {
      const { email } = route.request().postDataJSON();
      assert.equal(email, 'curator@example.test');
      signedIn = true;
    }
    if (path.endsWith('/auth/logout')) {
      signedIn = false;
      await route.fulfill({ status: 204 });
      return;
    }
    if (!signedIn) {
      await route.fulfill({ status: 401, json: { detail: 'Sign in.' } });
    } else if (path.endsWith('/curator/source-checks')) {
      await route.fulfill({ json: { items: [
        { edition: oldDate, checked_at: '2026-11-29T19:00:34Z',
          result: sourceCheckErrors ? 'error' : 'unchanged',
          reason: sourceCheckErrors ? 'connect_timeout' : null },
        { edition: newDate, checked_at: '2026-11-29T19:00:34Z',
          result: sourceCheckErrors ? 'error' : 'changed',
          reason: sourceCheckErrors ? 'http_503' : null },
      ] } });
    } else if (path.endsWith('/company-visits')) {
      const method = route.request().method();
      if (method === 'POST') {
        assert.deepEqual(route.request().postDataJSON(), { euid });
        visits = [
          { euid, name: company.name, cui: '42', county: 'Brașov', locality: 'Municipiul Brașov', last_visited_at: '2026-11-29T19:00:34Z' },
          { euid: 'ROONRC.TEST/PARTIAL', name: 'Firma sintetică din Codlea', cui: null, county: null, locality: 'Codlea', last_visited_at: '2026-07-01T21:30:56Z' },
        ];
        await route.fulfill({ status: 204 });
      } else if (method === 'DELETE') {
        visits = [];
        await route.fulfill({ status: 204 });
      } else {
        assert.equal(method, 'GET');
        if (visitState === 'loading') return;
        if (visitState === 'error') await route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
        else await route.fulfill({ json: { items: visits } });
      }
    } else if (path.endsWith('/saved-views')) {
      const body = route.request().postDataJSON();
      if (body.kind === 'analysis') {
        assert.equal(body.version_id, oldId);
        assert.deepEqual(body.filters, { group_by: 'legal_form', filter_value: 'Brașov', selected_group: { value: 'SRL' } });
        savedAnalysis = { ...body, slug: analysisSlug, created_at: '2026-11-29T00:00:00Z' };
        await route.fulfill({ status: 201, json: savedAnalysis });
        return;
      }
      assert.equal(body.kind, 'search');
      assert.equal(body.version_id, oldId);
      assert.equal(body.filters.q, '42');
      assert.equal(body.filters.county, 'Brașov');
      assert.equal(body.filters.sort, 'cui_desc');
      saved = { ...body, slug, created_at: '2026-11-29T00:00:00Z' };
      await route.fulfill({ status: 201, json: saved });
    } else {
      assert(path.endsWith('/auth/me') || path.endsWith('/auth/login'), path);
      await route.fulfill({ json: operator });
    }
  });
  await page.route('**/api/web/v1/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname.slice('/api/web/v1'.length);
    const cursor = url.searchParams.get('cursor');
    const requestedDate = url.searchParams.get('as_of');
    const version = url.searchParams.get('version') ?? newId;
    const row = state === 'long-text' ? {
      ...company, name: 'Compania sintetică pentru Servicii de Consultanță și Dezvoltare Regională Interjudețeană S.R.L.',
    } : company;
    const searchByCui = url.searchParams.has('cui');
    const rows = searchByCui ? [row] : [
      row,
      ...Array.from({ length: 5 }, (_, index) => ({
        ...company, euid: `ROONRC.J01/${index + 2}/2020`, cui: String(43 + index), name: `Firma sintetică ${index + 2} S.R.L.`,
      })),
    ];
    if ((state === 'loading' && path !== '/versions' && path !== '/company-filters')
      || (state === 'summary-loading' && path === '/diff/summary')) {
      return;
    }
    if (state === 'error' && path !== '/versions' && path !== '/company-filters') {
      await route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
      return;
    }
    if (state === 'rate-limit' && path === '/diff/summary') {
      await route.fulfill({ status: 429, headers: { 'Retry-After': '2' }, json: { detail: 'Limited' } });
      return;
    }
    const diffFilter = url.searchParams.get('change_type');
    const modified = { euid, change_type: 'modified', previous, current: row, changed_fields: ['county', 'locality'] };
    const added = { euid: 'ROONRC.J01/20/2020', change_type: 'added', previous: null,
      current: { ...row, euid: 'ROONRC.J01/20/2020', name: 'Firma apărută' }, changed_fields: [] };
    const removed = { euid: removedEuid, change_type: 'removed', current: null,
      previous: { ...previous, euid: removedEuid, name: 'Firma dispărută' }, changed_fields: [] };
    const response = {
      '/versions': { items: state === 'empty' ? [] : editions },
      '/aggregates': { by_county: [
        { county: 'Brașov', legal_form: 'SRL', count: version === oldId ? 5 : 9 },
        { county: 'Brașov', legal_form: 'SA', count: 2 },
        { county: 'București', legal_form: 'SRL', count: 3 },
        ...(state === 'long-text' ? [{ county: 'Județ sintetic cu o etichetă lungă', legal_form: 'Formă juridică sintetică cu o etichetă lungă', count: 3 }] : []),
        { county: null, legal_form: null, count: 1 },
      ] },
      '/company-filters': { version_id: version, legal_forms: ['SRL'], counties: ['Brașov'], localities: ['Municipiul Brașov'] },
      '/diff/summary': { comparison: state === 'empty' ? null : { previous_version_id: oldId, current_version_id: newId, added: 2, removed: 1, modified: 1 } },
      '/companies': {
        version_id: version, total: cursor ? null : rows.length + 1, next_cursor: cursor ? null : 'opaque-test-cursor',
        items: cursor ? [{ ...row, euid: 'ROONRC.J01/7/2020', name: 'A doua firmă sintetică' }] : rows,
      },
      [`/versions/${oldId}/diff/${newId}`]: {
        items: url.searchParams.get('euid') === removedEuid ? [removed]
          : diffFilter === 'changed' ? (cursor ? [removed] : [modified, added])
          : diffFilter === 'removed' ? [removed] : diffFilter === 'added' ? [added] : [modified],
        next_cursor: diffFilter === 'changed' && !cursor ? 'diff-test-cursor' : null,
      },
      [`/saved-views/${slug}`]: saved,
      [`/saved-views/${analysisSlug}`]: savedAnalysis,
      '/saved-views': { items: state === 'empty' ? [] : [
        ...[savedAnalysis, saved].filter(Boolean).map(view => ({
          slug: view.slug, kind: view.kind, edition: oldDate, created_at: view.created_at,
        })),
        ...(state === 'long-text' ? [{ slug: 'a'.repeat(64), kind: 'analysis', edition: newDate,
          created_at: '2026-11-29T00:00:00Z' }] : []),
      ] },
      [`/companies/${encodeURIComponent(removedEuid)}`]: requestedDate === oldDate
        ? { status: 'present', version_id: oldId, source, valid_from: oldDate, valid_to: newDate, company: removed.previous }
        : { status: 'absent', version_id: newId, source },
      [`/companies/${encodeURIComponent(euid)}`]: state === 'empty' || (requestedDate && requestedDate < oldDate)
        ? { status: 'unavailable' }
        : requestedDate && requestedDate < newDate
          ? { status: 'present', version_id: oldId, source, valid_from: oldDate, valid_to: newDate, company: previous }
          : { status: 'present', version_id: newId, source, valid_from: newDate, valid_to: null, company: row },
    }[path];
    assert(response, `Unexpected dashboard API request ${path}`);
    await route.fulfill({ json: response });
  });

  state = 'summary-loading';
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  const changeFilters = page.locator('.chips').getByRole('button');
  await changeFilters.first().waitFor();
  assert.equal(await changeFilters.count(), 3);
  for (const filter of await changeFilters.all()) {
    assert(await filter.isDisabled());
    assert.match(await filter.innerText(), /Se încarcă…/);
  }
  await captureSavedViewState('home-filter-loading');
  state = 'success';
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  await page.getByRole('heading', { name: 'Verifică o firmă înainte să semnezi cu ea.' }).waitFor();
  await page.getByText('+2', { exact: true }).waitFor();
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement?.textContent), 'Treci la conținut');
  await page.getByRole('link', { name: 'API și surse' }).click();
  await page.waitForURL(`**${dataPath}`);
  await page.getByRole('heading', { level: 1, name: 'Despre date' }).waitFor();
  const dataPage = page.getByRole('main');
  assert.equal(await page.getByRole('link', { name: 'API și surse' }).getAttribute('aria-current'), 'page');
  assert.match(await dataPage.getByRole('link', { name: 'OD_FIRME.CSV pe data.gov.ro' }).getAttribute('href'), /^https:\/\/data\.gov\.ro\//);
  assert.equal(await dataPage.getByRole('link', { name: 'CC BY 4.0' }).getAttribute('href'), 'https://creativecommons.org/licenses/by/4.0/');
  assert.deepEqual(await dataPage.locator('time').evaluateAll(items => items.map(item => item.dateTime)), [oldDate, newDate]);
  assert.deepEqual(await dataPage.locator('dt').allTextContents(), [
    'EUID', 'CUI', 'Nr. înmatriculare', 'Denumire', 'Formă juridică', 'Județ', 'Localitate', 'Data înmatriculării',
  ]);
  assert.equal(await dataPage.getByRole('link', { name: 'Documentația API' }).getAttribute('href'), '/docs');
  assert.equal(await dataPage.getByRole('heading', { name: 'Verificarea sursei ONRC' }).count(), 0);
  await captureSavedViewState('DS-CW-api.success');
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  await page.getByRole('searchbox').fill('42');
  await page.getByRole('searchbox').press('Enter');
  await page.waitForURL('**/rezultate?*');
  await page.getByRole('link', { name: /Compania sintetică/ }).waitFor();
  assert(requests.some(url => url.searchParams.get('cui') === '42'
    && url.searchParams.get('version') === newId && url.searchParams.get('include_total') === 'true'));
  assert.equal(new URL(page.url()).searchParams.get('version'), newId);
  await page.getByRole('button', { name: 'Încarcă următoarele' }).click();
  await page.getByRole('link', { name: /A doua firmă sintetică/ }).waitFor();
  assert(requests.some(url => url.searchParams.get('cursor') === 'opaque-test-cursor' && url.searchParams.get('version') === newId));

  await page.getByRole('link', { name: /Compania sintetică/ }).click();
  await page.getByRole('heading', { name: company.name }).waitFor();
  assert.equal(await page.getByRole('main').getByText(/Exportă (CSV|XLSX)/).count(), 0);
  await page.getByRole('cell', { name: 'Sectorul 6', exact: true }).waitFor();
  await page.getByRole('button', { name: 'Arată și câmpurile neschimbate' }).click();
  assert.equal(await page.getByRole('cell', { name: 'Neschimbat' }).count() > 0, true);
  const slider = page.getByRole('slider', { name: 'Alege data observației' });
  await slider.press('Home');
  await page.getByText('Indisponibil', { exact: true }).waitFor();
  await slider.press('End');
  await page.getByText('Observat', { exact: true }).waitFor();
  await page.locator('.observation').getByText(/până în prezent/).waitFor();
  await page.getByRole('button', { name: 'Temă întunecată' }).click();
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
  await page.getByRole('link', { name: /Înapoi la rezultate/ }).click();
  assert.equal(new URL(page.url()).searchParams.get('q'), '42');
  state = 'rate-limit';
  await page.goto(base, { waitUntil: 'domcontentloaded' });
  const retry = page.getByRole('button', { name: 'Încearcă din nou' });
  await retry.waitFor();
  assert(await retry.isDisabled());
  state = 'success';
  await retry.click();
  await page.getByText('+2', { exact: true }).waitFor();

  await page.goto(new URL(`${resultPath}?q=42&version=${oldId}&county=Bra%C8%99ov&sort=cui_desc`, base).href);
  await page.getByRole('link', { name: company.name }).waitFor();
  const csv = page.getByRole('link', { name: 'Exportă CSV' });
  const csvUrl = new URL(await csv.getAttribute('href'), base);
  assert.equal(csvUrl.pathname, '/api/web/v1/companies/export.csv');
  assert.deepEqual(Object.fromEntries(csvUrl.searchParams), {
    version: oldId, cui: '42', county: 'Brașov', sort: 'cui_desc',
  });
  const xlsx = page.getByRole('link', { name: 'Exportă XLSX' });
  assert.equal(await xlsx.count(), 1);
  const xlsxUrl = new URL(await xlsx.getAttribute('href'), base);
  assert.equal(xlsxUrl.pathname, '/api/web/v1/companies/export.xlsx');
  assert.equal(xlsxUrl.search, csvUrl.search);
  await captureSavedViewState('search-xlsx-export');
  await captureSavedViewState('search-csv-export');
  assert.equal(await page.getByRole('button', { name: 'Salvează căutarea' }).count(), 0);
  await page.getByRole('button', { name: 'Contul meu' }).click();
  await captureSavedViewState('sign-in');
  await page.getByLabel('Email').fill('curator@example.test');
  await page.getByLabel('Parolă').fill('synthetic-browser-fixture');
  await page.getByRole('button', { name: 'Autentifică-te' }).click();
  const saveSearch = page.getByRole('button', { name: 'Salvează căutarea' });
  await saveSearch.click();
  const savedLink = page.getByRole('link', { name: 'Deschide căutarea salvată' });
  assert.equal(await savedLink.getAttribute('href'), `/v/${slug}`);
  await captureSavedViewState('saved-search');
  await page.getByRole('link', { name: 'API și surse' }).click();
  await page.getByRole('heading', { name: 'Verificarea sursei ONRC' }).waitFor();
  await page.getByText('Modificată', { exact: true }).waitFor();
  await page.getByText('Neschimbată', { exact: true }).waitFor();
  await captureSavedViewState('DS-CW-api.curator');
  sourceCheckErrors = true;
  await page.reload();
  await page.getByText(/Eroare de verificare · data\.gov\.ro nu a răspuns \(conexiune expirată\)/)
    .waitFor({ timeout: 5000 });
  await page.getByText(/Eroare de verificare · data\.gov\.ro a răspuns cu HTTP 503/).waitFor({ timeout: 5000 });
  const sourceChecks = page.locator('section').filter({
    has: page.getByRole('heading', { name: 'Verificarea sursei ONRC' }),
  });
  await captureSavedViewState('DS-CW-api.curator-errors', sourceChecks);
  await page.getByRole('button', { name: 'Contul meu' }).click();
  const accountDialog = page.getByRole('dialog', { name: 'Contul meu' });
  await accountDialog.getByText('Conectat ca curator@example.test · Curator', { exact: true }).waitFor({ timeout: 5000 });
  await captureSavedViewState('account.curator', accountDialog);
  await page.getByRole('button', { name: 'Deconectează-te' }).click();
  await page.getByRole('dialog').waitFor({ state: 'hidden' });
  const beforeOpeningSaved = requests.length;
  await page.goto(new URL(`/v/${slug}`, base).href);
  await page.getByRole('link', { name: company.name }).waitFor();
  assert(requests.slice(beforeOpeningSaved).some(url => url.pathname.endsWith('/companies') && url.searchParams.get('version') === oldId
    && url.searchParams.get('county') === 'Brașov' && url.searchParams.get('sort') === 'cui_desc'));
  const savedCounty = page.locator('select[name="county"]');
  await page.locator('select[name="form"] option').filter({ hasText: 'SRL' }).waitFor({ state: 'attached' });
  assert.equal(await savedCounty.inputValue(), 'Brașov');
  assert.equal(new URL(page.url()).pathname, `/v/${slug}`);

  for (const [label, filter, companyName] of [
    ['Firmele modificate între ediții', 'modified', company.name],
    ['Firmele apărute', 'added', 'Firma apărută'],
    ['Firmele dispărute', 'removed', 'Firma dispărută'],
  ]) {
    await page.goto(base);
    await page.getByRole('link', { name: label, exact: true }).click();
    await page.getByRole('heading', { name: 'Compară ediții' }).waitFor();
    await page.getByRole('link', { name: companyName, exact: true }).waitFor();
    assert.equal(new URL(page.url()).searchParams.get('change_type'), filter);
  }
  await page.getByRole('link', { name: 'Toate schimbările' }).click();
  await page.getByRole('link', { name: 'Firma apărută', exact: true }).waitFor();
  await page.getByText('Sectorul 6', { exact: true }).waitFor();
  await page.getByRole('button', { name: 'Încarcă următoarele' }).click();
  await page.getByRole('link', { name: 'Firma dispărută', exact: true }).waitFor();
  assert(requests.some(url => url.pathname.endsWith(`/versions/${oldId}/diff/${newId}`)
    && url.searchParams.get('change_type') === 'changed' && url.searchParams.get('cursor') === 'diff-test-cursor'));
  const addedRow = page.getByRole('row').filter({ has: page.getByRole('link', { name: 'Firma apărută', exact: true }) });
  const removedRow = page.getByRole('row').filter({ has: page.getByRole('link', { name: 'Firma dispărută', exact: true }) });
  assert.deepEqual(await addedRow.getByRole('cell').allTextContents(), ['Apărută', 'Firma în registru', 'Nu', 'Da']);
  const removedLabel = 'Nu mai apare în registru';
  assert.deepEqual(await removedRow.getByRole('cell').allTextContents(), [removedLabel, 'Firma în registru', 'Da', 'Nu']);
  const comparisonNote = page.getByText(
    'Nu mai apare în registru = firma nu mai apare în exportul ONRC. Motivul (radiere, dizolvare, lichidare) nu este inclus în fișierul sursă OD_FIRME.CSV; se verifică pe site-ul ONRC.',
    { exact: true },
  );
  const changes = page.getByRole('table', { name: 'Schimbări în registru' });
  assert(await comparisonNote.isVisible());
  assert((await comparisonNote.boundingBox()).y < (await changes.boundingBox()).y);
  await captureSavedViewState('DS-CW-editii.registry-presence');
  await page.getByRole('link', { name: removedLabel, exact: true }).click();
  await page.getByRole('link', { name: 'Firma dispărută', exact: true }).waitFor();
  assert(requests.some(url => url.pathname.endsWith(`/versions/${oldId}/diff/${newId}`)
    && url.searchParams.get('change_type') === 'removed'));
  await page.getByRole('link', { name: 'Firma dispărută', exact: true }).click();
  await page.getByLabel('Ediția curentă').selectOption(newId);
  await page.getByLabel('Ediția anterioară').selectOption(oldId);
  const profilePresence = page.getByRole('row').filter({ has: page.getByRole('rowheader', { name: 'Firma în registru' }) });
  await profilePresence.waitFor({ timeout: 5000 });
  assert.deepEqual(await profilePresence.getByRole('cell').allTextContents(), ['Da', 'Nu']);
  assert(await page.getByText(removedLabel, { exact: true }).isVisible());
  await captureSavedViewState('DS-CW-istoric.registry-presence');
  await page.getByRole('link', { name: 'Compară ediții', exact: true }).click();
  await page.getByRole('heading', { name: 'Compară ediții' }).waitFor();
  await page.locator('select[name="from"]').selectOption(newId);
  await page.getByRole('button', { name: 'Compară', exact: true }).click();
  await page.getByText('Alege ediții în ordine cronologică', { exact: true }).waitFor();

  await page.getByRole('link', { name: 'Analiză', exact: true }).click();
  await page.getByRole('button', { name: 'SRL, 12 firme' }).waitFor();
  const tracks = await page.locator('.analysis-bar svg').evaluateAll(elements => elements.map(element => {
    const { x, width } = element.getBoundingClientRect();
    return `${x}:${width}`;
  }));
  assert.equal(new Set(tracks).size, 1);
  await page.locator('select[name="version"]').selectOption(oldId);
  await page.getByRole('button', { name: 'SRL, 8 firme' }).waitFor();
  await page.locator('select[name="group_by"]').selectOption('county');
  await page.locator('select[name="filter_value"]').selectOption('SRL');
  await page.getByRole('button', { name: 'Brașov, 5 firme' }).waitFor();
  assert.equal(await page.getByRole('button', { name: 'Indisponibil, 1 firmă' }).count(), 0);
  await page.locator('select[name="group_by"]').selectOption('legal_form');
  await page.locator('select[name="filter_value"]').selectOption('Brașov');
  await page.getByRole('button', { name: 'SRL, 5 firme' }).press('Enter');
  await page.getByText('Vezi datele', { exact: true }).click();
  await page.getByRole('cell', { name: '5', exact: true }).waitFor();
  assert.equal(await page.getByRole('rowheader', { name: 'SA', exact: true }).count(), 0);
  assert.equal(await page.getByRole('button', { name: 'Salvează vizualizarea' }).count(), 0);
  await page.getByRole('button', { name: 'Contul meu' }).click();
  await page.getByLabel('Email').fill('curator@example.test');
  await page.getByLabel('Parolă').fill('synthetic-browser-fixture');
  await page.getByRole('button', { name: 'Autentifică-te' }).click();
  await page.getByRole('button', { name: 'Salvează vizualizarea' }).click();
  assert.equal(await page.getByRole('link', { name: 'Deschide vizualizarea salvată' }).getAttribute('href'), `/v/${analysisSlug}`);
  await page.getByRole('button', { name: 'Contul meu' }).click();
  await page.getByRole('button', { name: 'Deconectează-te' }).click();
  await page.getByRole('dialog').waitFor({ state: 'hidden' });
  await page.goto(new URL(`/v/${analysisSlug}`, base).href);
  const restoredBar = page.getByRole('button', { name: 'SRL, 5 firme' });
  assert.equal(await restoredBar.getAttribute('aria-pressed'), 'true');
  assert.equal(await page.getByRole('button', { name: 'Salvează vizualizarea' }).count(), 0);
  assert.equal(new URL(page.url()).pathname, `/v/${analysisSlug}`);
  const savedViewsNav = page.getByRole('navigation').getByRole('link', { name: /Vizualizări salvate/ });
  assert.equal(await savedViewsNav.getAttribute('href'), savedViewsPath);
  await savedViewsNav.click();
  await page.getByRole('heading', { level: 1, name: 'Vizualizări salvate' }).waitFor();
  assert.equal(await page.getByRole('navigation').getByText('în curând').count(), 0);
  assert.equal(await savedViewsNav.getAttribute('aria-current'), 'page');
  const searchEntry = page.getByRole('listitem').filter({ hasText: slug });
  await searchEntry.getByText('Căutare', { exact: true }).waitFor();
  await searchEntry.getByText('19.10.2026', { exact: true }).waitFor();
  assert.equal(await searchEntry.locator('time').last().getAttribute('datetime'), saved.created_at);
  assert.equal(await searchEntry.getByRole('link').getAttribute('href'), `/v/${slug}`);
  const analysisEntry = page.getByRole('listitem').filter({ hasText: analysisSlug });
  await analysisEntry.getByText('Analiză', { exact: true }).waitFor();
  await analysisEntry.getByRole('link').focus();
  await page.keyboard.press('Enter');
  await page.waitForURL(`**/v/${analysisSlug}`);
  await page.getByRole('heading', { name: 'Vizualizare salvată' }).waitFor();
  if (captures) {
    await page.getByText('Vezi datele', { exact: true }).click();
    await captureSavedViewState('saved-analysis');
  }

  signedIn = false;
  await page.goto(new URL(visitsPath, base).href);
  await page.getByText('Autentifică-te pentru a vedea firmele vizitate.').waitFor();
  const visitsNav = page.getByRole('navigation').getByRole('link', { name: 'Firme vizitate' });
  assert.equal(await visitsNav.count(), 0);
  assert.equal(await page.getByRole('navigation').getByRole('link', { name: 'Istoric observat' }).count(), 0);
  await captureSavedViewState('DS-CW-vizitate.signed-out');
  signedIn = true;
  const visitRecorded = page.waitForResponse(response =>
    response.url().endsWith('/api/v1/company-visits') && response.request().method() === 'POST' && response.status() === 204);
  await page.goto(new URL(companyPath, base).href);
  await visitRecorded;
  await page.locator('#istoric').waitFor();
  await visitsNav.click();
  await page.waitForURL('**/vizitate');
  const visitLink = page.getByRole('listitem').getByRole('link', { name: company.name });
  await visitLink.waitFor();
  assert.equal(await visitLink.getAttribute('href'), companyPath);
  assert.equal(await visitsNav.getAttribute('aria-current'), 'page');
  const firstVisit = page.getByRole('listitem').filter({ hasText: company.name });
  assert.equal(await firstVisit.locator('time').textContent(), '29.11.2026, 21:00');
  await firstVisit.getByText('CUI 42 · Brașov · Municipiul Brașov', { exact: true }).waitFor();
  const partialVisit = page.getByRole('listitem').filter({ hasText: 'Firma sintetică din Codlea' });
  assert.equal(await partialVisit.locator('time').textContent(), '02.07.2026, 00:30');
  await partialVisit.getByText('Codlea', { exact: true }).waitFor();
  assert.doesNotMatch(await partialVisit.innerText(), /·/);
  await captureSavedViewState('DS-CW-vizitate.success');
  await page.getByRole('button', { name: 'Șterge istoricul' }).click();
  await page.getByText('Nu ai vizitat încă nicio firmă.').waitFor();
  assert.deepEqual(visits, []);
  await captureSavedViewState('DS-CW-vizitate.empty');

  if (captures) {
    for (visitState of ['loading', 'error', 'success']) {
      if (visitState === 'success') {
        visits = Array.from({ length: 50 }, (_, index) => ({
          euid: `${euid}-${index}`,
          name: `Compania sintetică pentru Servicii de Consultanță și Dezvoltare Regională Interjudețeană ${index + 1} S.R.L.`,
          last_visited_at: '2026-11-29T19:00:00Z',
        }));
      }
      await page.goto(new URL(visitsPath, base).href, { waitUntil: 'domcontentloaded' });
      if (visitState === 'success') {
        await page.getByRole('listitem').nth(49).waitFor();
      } else {
        await page.getByRole('main').locator(`.notice.${visitState}`).waitFor();
      }
      await captureSavedViewState(`DS-CW-vizitate.${visitState === 'success' ? 'long-text' : visitState}`);
    }
  }
  operator = { email: 'admin@example.test', role: 'admin' };
  signedIn = true;
  await page.goto(base);
  await page.getByRole('link', { name: 'Firme vizitate' }).waitFor();
  await page.getByRole('button', { name: 'Contul meu' }).click();
  await accountDialog.getByText('Conectat ca admin@example.test · Administrator', { exact: true }).waitFor({ timeout: 5000 });
  await captureSavedViewState('account.admin', accountDialog);
  await page.keyboard.press('Escape');
  await accountDialog.waitFor({ state: 'hidden' });
  signedIn = false;

  const nav = page.getByRole('navigation', { name: 'Navigare principală' });
  const openMenu = page.getByRole('button', { name: 'Deschide meniul' });
  const closeMenu = page.getByRole('button', { name: 'Închide meniul' });
  const menuToggle = page.getByRole('button', { name: /^(Deschide|Închide) meniul$/ });
  const firstNavLink = nav.getByRole('link', { name: 'Caută firme' });
  for (const width of [1440, 861]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto(base);
    await firstNavLink.waitFor();
    assert.equal(await menuToggle.count(), 0);
    const sidebar = await nav.boundingBox();
    const main = await page.getByRole('main').boundingBox();
    assert.equal(sidebar.width, 248);
    assert.equal(main.x, sidebar.x + sidebar.width);
    assert.equal(main.y, sidebar.y);
    await page.keyboard.press('Escape');
    assert(await nav.isVisible());
  }

  await page.setViewportSize({ width: 360, height: 640 });
  await page.goto(base);
  const search = page.getByRole('searchbox');
  await search.waitFor();
  assert.equal(await nav.count(), 0, 'Mobile navigation starts hidden');
  assert((await search.boundingBox()).y < 640, 'Company search starts in the first screen');
  assert.equal(await openMenu.getAttribute('aria-expanded'), 'false');
  assert(await openMenu.evaluate(button => button.nextElementSibling?.classList.contains('brand')));
  const controlledNav = await openMenu.getAttribute('aria-controls');
  assert(controlledNav);
  assert.equal(await page.locator('nav').getAttribute('id'), controlledNav);

  async function expectDrawerClosed() {
    await nav.waitFor({ state: 'hidden' });
    assert.equal(await openMenu.getAttribute('aria-expanded'), 'false');
    assert(await openMenu.evaluate(button => document.activeElement === button));
  }

  await openMenu.click();
  await firstNavLink.and(page.locator(':focus')).waitFor();
  assert.equal(await closeMenu.getAttribute('aria-expanded'), 'true');
  await nav.getByText('Ediția curentă', { exact: true }).waitFor();
  for (const name of ['Compară ediții', 'Analiză', 'Vizualizări salvate', 'API și surse']) {
    assert(await nav.getByRole('link', { name, exact: true }).isVisible());
  }
  await closeMenu.click();
  await expectDrawerClosed();

  await openMenu.press('Enter');
  await firstNavLink.and(page.locator(':focus')).waitFor();
  await page.keyboard.press('Escape');
  await expectDrawerClosed();

  await openMenu.click();
  await nav.waitFor();
  await page.mouse.click(354, 500);
  await expectDrawerClosed();

  await openMenu.click();
  const sourcesLink = nav.getByRole('link', { name: 'API și surse' });
  await sourcesLink.evaluate(link => link.addEventListener('click', event => event.preventDefault(), { once: true }));
  await sourcesLink.click();
  await expectDrawerClosed();
  await openMenu.click();
  await sourcesLink.click();
  await page.waitForURL(`**${dataPath}`);
  await page.getByRole('heading', { name: 'Despre date' }).waitFor();
  assert.equal(await openMenu.getAttribute('aria-expanded'), 'false');

  await page.setViewportSize({ width: 860, height: 800 });
  await openMenu.click();
  await nav.waitFor();
  await page.setViewportSize({ width: 861, height: 800 });
  await menuToggle.waitFor({ state: 'hidden' });
  assert(await nav.isVisible());
  await page.setViewportSize({ width: 860, height: 800 });
  await openMenu.waitFor();
  assert.equal(await openMenu.getAttribute('aria-expanded'), 'false');
  assert.equal(await nav.count(), 0);

  if (captures) {
    const paths = { 'DS-CW-registru.start': '/', 'DS-CW-registru.results': resultPath,
      'DS-CW-istoric.company': companyPath, 'DS-CW-editii': '/editii', 'DS-CW-analiza': '/analiza',
      'DS-CW-vizualizari': savedViewsPath };
    for (const width of [360, 768, 1440]) {
      const directory = resolve(captures, String(width));
      await mkdir(directory, { recursive: true });
      await page.setViewportSize({ width, height: 950 });
      for (const theme of ['light', 'dark']) {
        await page.evaluate(theme => localStorage.setItem('companywatch-theme', theme), theme);
        for (const [id, path] of Object.entries(paths)) {
          for (state of ['empty', 'loading', 'error', 'success', 'long-text']) {
            await page.goto(new URL(path, base).href, { waitUntil: 'domcontentloaded' });
            if (state === 'success' || state === 'long-text') {
              const ready = id.endsWith('.start') ? page.getByText('+2', { exact: true })
                : id.endsWith('.results') ? page.locator('.result').first()
                : id === 'DS-CW-analiza' ? page.locator('.analysis-bar').first()
                : id === 'DS-CW-vizualizari' ? page.getByRole('listitem').first()
                : id === 'DS-CW-editii' ? page.locator('.changelog-row').first() : page.locator('.comparison').first();
              await ready.waitFor();
            } else {
              await page.locator(`.notice.${state}`).first().waitFor();
            }
            if (state === 'success' || state === 'long-text') {
              await page.locator('nav .edition').waitFor({ state: 'attached' });
            }
            if (id.endsWith('.company') && state !== 'loading') {
              await page.locator(state === 'error' ? '.history .notice.error' : '.history .observation').waitFor();
            }
            await page.evaluate(() => document.fonts.ready);
            assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, `${id} ${theme} ${state}`);
            assert.equal(await page.locator('html').getAttribute('data-theme'), theme);
            await page.screenshot({ path: resolve(directory, `${id}.${theme}.${state}.png`), fullPage: true, animations: 'disabled' });
            if (width <= 860 && id.endsWith('.start') && state === 'success') {
              await openMenu.click();
              await firstNavLink.and(page.locator(':focus')).waitFor();
              await page.screenshot({ path: resolve(directory, `DS-CW-registru.menu.${theme}.png`), animations: 'disabled' });
              await page.keyboard.press('Escape');
            }
          }
        }
      }
    }
  }
  assert(requests.every(url => url.pathname.startsWith('/api/web/v1/')
    || /^\/api\/v1\/(auth\/(me|login|logout)|saved-views|company-visits|curator\/source-checks)$/.test(url.pathname)));
  assert.deepEqual(errors, []);
  console.log('Dashboard browser checks passed.');
} finally {
  await browser.close();
}
