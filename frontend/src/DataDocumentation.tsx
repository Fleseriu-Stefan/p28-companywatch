import { formatDate } from './api';

const editions = [
  { date: '2026-10-19', catalog: 'https://data.gov.ro/dataset/firme-19-10-2026', rows: '120.000' },
  { date: '2026-11-04', catalog: 'https://data.gov.ro/dataset/firme-04-11-2026', rows: '120.163' },
];

const fields = [
  ['EUID', 'Identificatorul unic european al firmei, folosit pentru a urmări aceeași firmă între ediții.'],
  ['CUI', 'Codul unic de identificare fiscală. Poate lipsi sau poate fi invalid în sursă.'],
  ['Nr. înmatriculare', 'Numărul atribuit firmei la înregistrarea în registrul comerțului.'],
  ['Denumire', 'Numele firmei în forma publicată de ONRC.'],
  ['Formă juridică', 'Tipul de organizare juridică, de exemplu SRL, SA sau SNC.'],
  ['Județ', 'Județul în care se află sediul social declarat în ediție.'],
  ['Localitate', 'Localitatea sediului social declarat în ediție.'],
  ['Data înmatriculării', 'Data la care firma a fost înregistrată în registrul comerțului.'],
];

export function DataDocumentation() {
  return <>
    <h1>Despre date</h1>
    <section className="panel">
      <h2>Sursă și licență</h2>
      <p>CompanyWatch folosește exportul <a href="https://data.gov.ro/dataset/c2c88c9d-4824-45f1-90ec-656f1c0d8785/resource/869eac01-8480-4ac6-a18d-d0f044b0db80">OD_FIRME.CSV pe data.gov.ro</a>,
        publicat de Oficiul Național al Registrului Comerțului (ONRC) sub licența <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
        CompanyWatch validează și filtrează exportul înainte de publicare.</p>
    </section>
    <section className="panel">
      <h2>Ediții publicate</h2>
      <p>ONRC publică exporturi datate. Cele două ediții de mai jos au apărut în catalog la 17 zile distanță.
        Frecvența regulată de publicare a ONRC rămâne neconfirmată. Un curator aprobă fiecare ediție înainte
        de publicarea în CompanyWatch.</p>
      <ul>
        {editions.map(edition => <li key={edition.date}>
          <a href={edition.catalog}><time dateTime={edition.date}>{formatDate(edition.date)}</time></a>
          {' · '}{edition.rows} firme
        </li>)}
      </ul>
    </section>
    <section className="panel">
      <h2>Dicționar de date</h2>
      <dl>
        {fields.map(([label, meaning]) => <div key={label}><dt>{label}</dt><dd>{meaning}</dd></div>)}
      </dl>
    </section>
    <section className="panel">
      <h2>Limitări cunoscute</h2>
      <ul>
        <li>Fiecare ediție conține un subset reproductibil de aproximativ 120.000 de firme, selectat
          cu același prag aplicat amprentei SHA-256 a EUID-ului (D-018).</li>
        <li>Sucursalele și rândurile cu clasificare incertă, EUID lipsă sau duplicat intră în carantină.</li>
        <li>Exportul folosit nu include date financiare.</li>
        <li>Denumirile din sursă pot conține inconsecvențe de scriere, inclusiv ghilimele neuniforme.</li>
      </ul>
    </section>
    <p><a className="button" href="/docs">Documentația API</a></p>
  </>;
}
