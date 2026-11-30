import { useEffect, useState, type CSSProperties } from 'react';
import { endpoint, formatDate, operatorRequest, useRead, type Company, type DiffRow, type Edition, type Observed } from './api';
import { Icon, Notice, SourceLink } from './components';

export const companyFields: [Exclude<keyof Company, 'euid'>, string][] = [
  ['county', 'Județ'], ['locality', 'Localitate'], ['name', 'Denumire'], ['cui', 'CUI'],
  ['registration', 'Număr de înmatriculare'], ['legal_form', 'Formă juridică'], ['registration_date', 'Data înmatriculării'],
];
export const changeLabels = { added: 'Apărută', removed: 'Nu mai apare în registru', modified: 'Modificată', unchanged: 'Neschimbată' };
export const registryPresenceLabel = 'Firma în registru';
const day = 86_400_000;
const iso = (offset: number) => new Date(offset * day).toISOString().slice(0, 10);
const dayNumber = (date: string) => Date.parse(date + 'T00:00:00Z') / day;
const unavailable = 'Indisponibil';

function diffPath(euid: string, before: string, after: string) {
  return endpoint(`/versions/${before}/diff/${after}`, { euid });
}

export function FieldValue({ field, company }: { field: keyof Company; company: Company | null }) {
  if (!company) return <>Absentă din ediție</>;
  return <>{field === 'registration_date' ? formatDate(company[field]) : company[field] ?? unavailable}</>;
}

function Comparison({ editions, current, euid }: { editions: Edition[]; current?: Edition; euid: string }) {
  const earlier = current ? editions.filter(edition => edition.edition < current.edition).at(-1) : undefined;
  const [previousId, setPreviousId] = useState(earlier?.version_id ?? '');
  const [currentId, setCurrentId] = useState(current?.version_id ?? '');
  const [expanded, setExpanded] = useState(false);
  const before = editions.find(edition => edition.version_id === previousId);
  const after = editions.find(edition => edition.version_id === currentId);
  const valid = before && after && before.edition < after.edition;
  const { load, retry } = useRead<{ items: DiffRow[] }>(valid ? diffPath(euid, previousId, currentId) : null);
  const row = load.state === 'success' ? load.data.items[0] : undefined;
  function editionLabel(edition: Edition) {
    const date = formatDate(edition.edition);
    return editions.filter(item => item.edition === edition.edition).length > 1
      ? `${date} · ${edition.version_id.slice(0, 8)}` : date;
  }
  const fields = companyFields.filter(([field]) => row?.changed_fields.includes(field));
  const unchanged = companyFields.filter(([field]) => !row?.changed_fields.includes(field));

  return <section>
    <h2>Ce s-a schimbat</h2>
    <p className="muted">Compară câmpurile observate în cele două exporturi ONRC.</p>
    <div className="flow pair">
      <label>Ediția anterioară
        <select value={previousId} onChange={event => setPreviousId(event.currentTarget.value)}>
          <option value="">Alege ediția</option>
          {editions.map(edition => <option value={edition.version_id} key={edition.version_id}>{editionLabel(edition)}</option>)}
        </select>
        {before && <SourceLink source={before.source} edition={before.edition} />}
      </label>
      <span aria-hidden="true">→</span>
      <label>Ediția curentă
        <select value={currentId} onChange={event => setCurrentId(event.currentTarget.value)}>
          <option value="">Alege ediția</option>
          {editions.map(edition => <option value={edition.version_id} key={edition.version_id}>{editionLabel(edition)}</option>)}
        </select>
        {after && <SourceLink source={after.source} edition={after.edition} />}
      </label>
    </div>
    {!before || !after
      ? <Notice state="empty" title="Alege două ediții publicate" />
      : !valid
        ? <Notice state="error" title="Alege ediții în ordine cronologică">Ediția anterioară trebuie să fie mai veche.</Notice>
        : load.state === 'loading'
          ? <Notice state="loading" title="Comparăm cele două ediții" />
          : load.state === 'error'
            ? <Notice state="error" title="Comparația nu s-a încărcat" retry={retry} error={load.error} />
            : !row
              ? <Notice state="empty" title="Firma este absentă din ambele ediții selectate" />
              : <div className="panel">
                <p className="comparison-status"><span className="badge">{changeLabels[row.change_type]}</span></p>
                <table className="comparison">
                  <thead><tr><th scope="col">Câmp</th><th scope="col">{formatDate(before.edition)}</th><th scope="col">{formatDate(after.edition)}</th></tr></thead>
                  <tbody>
                    {row.previous && row.current
                      ? fields.map(([field, label], index) => <tr key={field}>
                          <th scope="row">{label}</th>
                          <td className="old-value"><FieldValue field={field} company={row.previous} /></td>
                          <td><span className={`new-value${index ? ' late' : ''}`}>
                            {['name', 'locality', 'county'].includes(field) && <Icon name={field === 'name' ? 'edit' : 'place'} />}
                            <FieldValue field={field} company={row.current} />
                          </span></td>
                        </tr>)
                      : <tr><th scope="row">{registryPresenceLabel}</th><td>{row.previous ? 'Da' : 'Nu'}</td><td>{row.current ? 'Da' : 'Nu'}</td></tr>}
                  </tbody>
                </table>
                {row.previous && row.current && unchanged.length > 0 && <>
                  <div className={`fold${expanded ? ' open' : ''}`} id="unchanged" inert={!expanded}><div>
                    <table className="comparison" aria-label="Câmpuri neschimbate"><tbody>
                      {unchanged.map(([field, label]) => <tr key={field}><th scope="row">{label}</th>
                        <td><FieldValue field={field} company={row.previous} /></td><td className="muted">Neschimbat</td></tr>)}
                    </tbody></table>
                  </div></div>
                  <button type="button" className="flow toggle" aria-expanded={expanded} aria-controls="unchanged" onClick={() => setExpanded(!expanded)}>
                    <span>{expanded ? 'Ascunde câmpurile neschimbate' : 'Arată și câmpurile neschimbate'}</span><Icon name="down" />
                  </button>
                </>}
              </div>}
  </section>;
}

const shortDate = new Intl.DateTimeFormat('ro-RO', { month: 'short', day: 'numeric', timeZone: 'UTC' });

function History({ editions, euid, current }: { editions: Edition[]; euid: string; current?: Edition }) {
  useEffect(() => {
    if (location.hash === '#istoric') document.getElementById('istoric')?.scrollIntoView();
  }, []);
  const dates = [...new Set(editions.map(edition => edition.edition))];
  const first = dates[0];
  const latest = dates.at(-1);
  const min = first ? dayNumber(first) - 18 : Math.floor(Date.now() / day) - 18;
  const max = Math.max(latest ? dayNumber(latest) + 16 : min + 18, Math.floor(Date.now() / day));
  const [position, setPosition] = useState(current ? dayNumber(current.edition) : max);
  const date = iso(position);
  const visibleDates = dates.length <= 3 ? dates : dates.filter(value => value === first || value === latest || value === current?.edition);
  const fraction = (value: number) => (value - min) / (max - min) * 100;
  const label = shortDate.format(new Date(position * day));
  const { load, retry } = useRead<Observed>(endpoint(`/companies/${encodeURIComponent(euid)}`, { as_of: date }), 250);
  const observed = load.state === 'success' ? load.data : null;
  const sourceEdition = editions.find(edition => edition.version_id === observed?.version_id)?.edition;
  const observedLocation = [observed?.company?.county, observed?.company?.locality].filter(Boolean).join(', ');
  return <section className="history" id="istoric">
    <h2>Unde era firma la o anumită dată</h2>
    <p className="muted">Alege o dată. Răspunsul folosește ultima ediție publicată până la acea dată.</p>
    {first && <div className="timeline">
      <span className="axis" aria-hidden="true" style={{ '--first-edition': `${fraction(dayNumber(first))}%` } as CSSProperties} />
      {visibleDates.map(edition => <span aria-hidden="true" className="date-point" key={edition}
        style={{ left: `${fraction(dayNumber(edition))}%` }}>{shortDate.format(new Date(dayNumber(edition) * day))}</span>)}
      <span className="pin" aria-hidden="true" style={{ left: `clamp(28px, ${fraction(position)}%, calc(100% - 28px))` }}>{label}</span>
      <input type="range" min={min} max={max} value={position}
        aria-label="Alege data observației" aria-valuetext={formatDate(date)}
        onChange={event => setPosition(Number(event.currentTarget.value))} />
    </div>}
    {load.state === 'loading' && <Notice state="loading" title="Căutăm ediția potrivită datei" />}
    {load.state === 'error' && <Notice state="error" title="Istoricul nu s-a încărcat" retry={retry} error={load.error} />}
    {observed && <div className="panel observation" role="status">
      <h3>{observed.status === 'present' ? observedLocation || 'Localitate indisponibilă'
        : observed.status === 'absent' ? 'Firma este absentă din ediție' : 'Fără date pentru această perioadă'}</h3>
      <span className={`badge${observed.status === 'present' ? '' : ' unavailable'}`}>
        {observed.status === 'present' ? 'Observat' : observed.status === 'absent' ? 'Absentă' : 'Indisponibil'}
      </span>
      {observed.valid_from && <p className="muted">
        Valabil din {formatDate(observed.valid_from)}{observed.valid_to ? ` până la ${formatDate(observed.valid_to)} (exclusiv)` : ' până în prezent'}.
        {observed.source && <> <SourceLink source={observed.source} edition={sourceEdition} />{sourceEdition && ` · ${formatDate(sourceEdition)}`}</>}
      </p>}
      {observed.status === 'unavailable' && <p className="muted">
        {first ? `Prima ediție disponibilă este din ${formatDate(first)}.` : 'Istoricul apare când este publicată o ediție.'}
      </p>}
    </div>}
  </section>;
}

export function CompanyPage({ editions, current, selected, euid, query, signedIn }: {
  editions: Edition[]; current?: Edition; selected?: Edition; euid: string; query: URLSearchParams; signedIn: boolean;
}) {
  const link = '/rezultate?' + query;
  const profile = useRead<Observed>(endpoint(`/companies/${encodeURIComponent(euid)}`, {
    as_of: selected && selected.version_id !== current?.version_id ? selected.edition : undefined,
  }));
  const observed = profile.load.state === 'success' ? profile.load.data : null;
  // A date alone cannot select a pinned version when editions share a date or publication changed.
  const needsPinned = Boolean(observed && selected && observed.version_id !== selected.version_id);
  const pinned = useRead<{ items: DiffRow[] }>(needsPinned && selected
    ? diffPath(euid, selected.version_id, selected.version_id) : null);
  const company = needsPinned ? (pinned.load.state === 'success' ? pinned.load.data.items[0]?.current : null) : observed?.company;
  const edition = needsPinned ? selected : editions.find(item => item.version_id === observed?.version_id);
  const from = edition?.edition;
  const source = needsPinned ? selected?.source : observed?.source;
  const load = needsPinned ? pinned.load : profile.load;
  const retry = needsPinned ? pinned.retry : profile.retry;
  const visitedEuid = company?.euid;
  useEffect(() => {
    if (signedIn && visitedEuid) {
      void operatorRequest('/company-visits', { euid: visitedEuid }, { keepalive: true }).catch(() => {
        // A visit write is independent of the public profile.
      });
    }
  }, [signedIn, visitedEuid]);
  return <>
    <a className="back" href={link}>‹ Înapoi la rezultate</a>
    <section className="flow between company-head">
      <div>
        {company && from && <span className="stamp added"><span className="dot" aria-hidden="true" />Prezentă în ediția din {formatDate(from)}</span>}
        <h1>{company?.name ?? 'Profilul firmei'}</h1>
        {company && <div className="flow muted company-meta">
          <span>CUI <b>{company.cui ?? unavailable}</b></span>
          <span>Nr. înmatriculare <b>{company.registration ?? unavailable}</b></span>
          <span>Formă juridică <b>{company.legal_form ?? unavailable}</b></span>
        </div>}
        {source && from && <small><SourceLink source={source} edition={from} /> · {formatDate(from)}</small>}
      </div>
    </section>
    {load.state === 'loading' && <Notice state="loading" title="Pregătim profilul firmei" />}
    {load.state === 'error' && <Notice state="error" title="Profilul nu s-a încărcat" retry={retry} error={load.error} />}
    {load.state === 'success' && !company && <Notice state="empty" title={from ? 'Firma este absentă din ediție' : 'Profilul nu este disponibil'} />}
    <div className="company-columns">
      <div>
        <Comparison euid={euid} editions={editions} current={edition ?? selected ?? current} key={(edition ?? selected ?? current)?.version_id} />
        <History euid={euid} editions={editions} current={edition ?? selected ?? current} key={(edition ?? selected ?? current)?.version_id} />
      </div>
      {company && <aside className="general">
        <h3>Date generale</h3>
        <dl><dt>Sediu</dt><dd>{[company.locality, company.county].filter(Boolean).join(', ') || unavailable}</dd>
          <dt>Data înmatriculării</dt><dd>{formatDate(company.registration_date)}</dd>
          <dt>Formă juridică</dt><dd>{company.legal_form ?? unavailable}</dd><dt>EUID</dt><dd>{company.euid}</dd>
        </dl>
        {source && from && <><h3>De unde vin datele</h3>
          <p className="muted"><SourceLink source={source} edition={from} /> · {formatDate(from)}<br />
            Registrul ONRC, fișierul OD_FIRME.CSV · {source.license}</p>
        </>}
      </aside>}
    </div>
  </>;
}
