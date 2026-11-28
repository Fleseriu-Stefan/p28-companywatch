import assert from 'node:assert/strict';
import { mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [toolsDirectory] = process.argv.slice(2);
assert(toolsDirectory, 'Pass the directory containing the browser tools.');
const require = createRequire(resolve(toolsDirectory, 'package.json'));
const { chromium } = require('playwright-core');
const { default: bundled } = require('@sparticuz/chromium');
const source = new URL('./index.html', import.meta.url);
const output = new URL('../../screens/registrul-onrc-draft2/', import.meta.url);
const states = ['empty', 'loading', 'error', 'success', 'long-text'];
const screens = {
  start: 'DS-CW-registru.start',
  results: 'DS-CW-registru.results',
  company: 'DS-CW-istoric.company',
};
const themes = ['light', 'dark'];
const widths = [360, 768, 1440];
const apiDocs = 'https://companywatch-sf.austriaeast.cloudapp.azure.com/docs';

function urlFor(settings) {
  const url = new URL(source);
  url.search = new URLSearchParams(settings);
  return url.href;
}

const browser = await chromium.launch({
  executablePath: await bundled.executablePath(),
  args: bundled.args,
});

try {
  const page = await browser.newPage({ reducedMotion: 'reduce', locale: 'ro-RO' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.setViewportSize({ width: 360, height: 950 });
  await page.goto(urlFor({ screen: 'start', theme: 'light' }));
  const sidebar = page.getByRole('navigation');
  assert.equal(await sidebar.getByRole('link', { name: 'API și surse' }).getAttribute('href'), apiDocs);
  assert.equal(await sidebar.getByText('Administrare', { exact: true }).count(), 0);
  for (const label of ['Analiză', 'Vizualizări salvate']) {
    const item = sidebar.getByRole('link', { name: `${label} în curând`, exact: true });
    assert.equal(await item.getAttribute('aria-disabled'), 'true');
    assert.equal(await item.getAttribute('href'), null);
  }
  let count = 0;
  for (const width of widths) {
    const directory = new URL(`${width}/`, output);
    await mkdir(directory, { recursive: true });
    await page.setViewportSize({ width, height: 950 });
    for (const theme of themes) {
      for (const [screen, filePrefix] of Object.entries(screens)) {
        for (const state of states) {
          await page.goto(urlFor({ screen, state, theme }));
          const view = await page.evaluate(async () => {
            await document.fonts.ready;
            return {
              width: document.documentElement.scrollWidth,
              theme: document.documentElement.dataset.theme,
              headings: document.querySelectorAll('h1').length,
              fonts: [...document.fonts].filter(font => font.status === 'loaded').map(font => font.family),
              undersizedControls: [...document.querySelectorAll('main button, main select, header button, nav a')]
                .filter(control => control.getBoundingClientRect().height > 0)
                .filter(control => {
                  const { width, height } = control.getBoundingClientRect();
                  return width < 44 || height < 44;
                }).map(control => control.textContent.trim() || control.getAttribute('aria-label')),
              previewControls: [...document.querySelectorAll('button, select')].some(
                item => ['Perspectivă', 'Stare'].includes(item.textContent.trim()),
              ),
            };
          });
          const context = [width, theme, screen, state].join(' ');
          assert.equal(view.width, width, context + ' horizontal overflow');
          assert.equal(view.theme, theme, context + ' theme');
          assert.equal(view.headings, 1, context + ' heading');
          assert(view.fonts.includes('Bricolage Grotesque') && view.fonts.includes('Public Sans'), context + ' fonts');
          assert(!view.previewControls, context + ' preview controls');
          assert.deepEqual(view.undersizedControls, [], context + ' touch targets');
          const file = new URL(`${filePrefix}.${theme}.${state}.png`, directory);
          await page.screenshot({ path: file.pathname, fullPage: true, animations: 'disabled' });
          count++;
        }
      }
    }
  }

  await page.setViewportSize({ width: 360, height: 950 });
  await page.goto(urlFor({ screen: 'start', theme: 'light' }));
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement?.textContent), 'Treci la conținut');
  await page.getByRole('searchbox').fill('50629610');
  await page.getByRole('searchbox').press('Enter');
  await page.waitForURL('**/*screen=results*');
  assert.equal(await page.locator('.result').count(), 1);
  await page.getByRole('link', { name: /Sentinel One/ }).click();
  await page.getByRole('button', { name: 'Arată și câmpurile neschimbate' }).click();
  assert.equal(await page.locator('#unchanged').getAttribute('class'), 'fold open');
  await page.getByRole('slider').press('Home');
  assert.match(await page.locator('#observation').innerText(), /Indisponibil/);
  await page.getByRole('slider').press('End');
  assert.match(await page.locator('#observation').innerText(), /04\.11\.2026/);
  await page.getByRole('button', { name: 'Temă întunecată' }).click();
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark');
  for (const role of ['Curator', 'Administrator']) {
    await page.getByRole('button', { name: 'Autentificare' }).click();
    await page.getByRole('button', { name: role, exact: true }).click();
    await sidebar.getByText('Administrare', { exact: true }).waitFor();
    for (const label of ['Calitate', 'Schemă']) {
      const item = sidebar.getByRole('link', { name: `${label} în curând`, exact: true });
      assert.equal(await item.getAttribute('aria-disabled'), 'true');
      assert.equal(await item.getAttribute('href'), null);
    }
    const iconPaths = await sidebar.locator('svg path').evaluateAll(paths => paths.map(path => path.getAttribute('d')));
    assert.equal(new Set(iconPaths).size, iconPaths.length, 'distinct sidebar icons');
    assert.equal(await sidebar.getByRole('link', { name: 'Acces în curând', exact: true }).count(), role === 'Administrator' ? 1 : 0);
    const roleScreens = new URL('administrare/', output);
    await mkdir(roleScreens, { recursive: true });
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({
      path: new URL(`DS-CW-istoric.company.dark.${role.toLowerCase()}.png`, roleScreens).pathname,
      fullPage: true,
      animations: 'disabled',
    });
    await page.getByRole('button', { name: 'Contul meu' }).click();
    await page.getByRole('button', { name: 'Deconectare' }).click();
    await sidebar.getByText('Administrare', { exact: true }).waitFor({ state: 'detached' });
  }
  await page.goto(urlFor({ screen: 'results', state: 'error', theme: 'light' }));
  await page.getByRole('link', { name: 'Încearcă din nou' }).click();
  assert.equal(await page.locator('.result').count(), 6);
  await page.getByRole('link', { name: 'Încarcă următoarele' }).click();
  assert.equal(await page.locator('.result').count(), 8);
  assert.deepEqual(errors, []);
  console.log(`${count} matrix captures, two authenticated captures, and Chromium interaction checks passed.`);
} finally {
  await browser.close();
}
