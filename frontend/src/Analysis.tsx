import { useState } from 'react';
import { ApiError, endpoint, formatDate, numberFormat, operatorRequest, useRead, type AnalysisFilters, type CountyCount, type Edition, type SavedAnalysis } from './api';
import { Notice, SourceLink } from './components';

const initialFilters: AnalysisFilters = { group_by: 'legal_form', filter_value: null, selected_group: null };
const groupLabel = (value: string | null) => value ?? 'Indisponibil';

function chartRows(rows: CountyCount[], filters: AnalysisFilters) {
  const dimension = filters.group_by;
  const opposite = dimension === 'county' ? 'legal_form' : 'county';
  const options = new Set<string>();
  const counts = new Map<string | null, number>();
  for (const row of rows) {
    const value = row[opposite];
    if (value) options.add(value);
    if (filters.filter_value !== null && filters.filter_value !== value) continue;
    const group = row[dimension];
    counts.set(group, (counts.get(group) ?? 0) + row.count);
  }
  return {
    options: [...options].sort((a, b) => a.localeCompare(b, 'ro')),
    groups: [...counts].sort(([a, countA], [b, countB]) => countB - countA || groupLabel(a).localeCompare(groupLabel(b), 'ro')),
  };
}

function SaveAnalysis({ version, filters, signedIn, onSignOut }: {
  version: string; filters: AnalysisFilters; signedIn: boolean; onSignOut: () => void;
}) {
  const [saving, setSaving] = useState(false);
  const [href, setHref] = useState('');
  const [error, setError] = useState('');

  async function save() {
    setSaving(true);
    setError('');
    try {
      const response = await operatorRequest('/saved-views', { kind: 'analysis', version_id: version, filters });
      const view: SavedAnalysis = await response.json();
      setHref(`/v/${encodeURIComponent(view.slug)}`);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        onSignOut();
        setError('Sesiunea a expirat. Autentifică-te pentru a salva vizualizarea.');
      } else setError('Vizualizarea nu a putut fi salvată. Încearcă din nou.');
    } finally {
      setSaving(false);
    }
  }

  if (!signedIn && !href && !error) return null;
  return <div>
    {href ? <a className="button" href={href}>Deschide vizualizarea salvată</a>
      : signedIn && <button type="button" disabled={saving} onClick={save}>{saving ? 'Se salvează…' : 'Salvează vizualizarea'}</button>}
    {error && <p role="alert">{error}</p>}
  </div>;
}

export function Analysis({ editions, current, saved, signedIn, onSignOut }: {
  editions: Edition[]; current?: Edition; saved?: SavedAnalysis; signedIn: boolean; onSignOut: () => void;
}) {
  const [version, setVersion] = useState(saved?.version_id ?? current?.version_id ?? editions.at(-1)?.version_id ?? '');
  const [filters, setFilters] = useState(saved?.filters ?? initialFilters);
  const edition = editions.find(item => item.version_id === version);
  const { load, retry } = useRead<{ by_county: CountyCount[] }>(edition ? endpoint('/aggregates', { version }) : null);
  const { groups, options } = chartRows(load.state === 'success' ? load.data.by_county : [], filters);
  const maximum = groups[0]?.[1] || 1;
  const byCounty = filters.group_by === 'county';
  const filterLabel = byCounty ? 'Formă juridică' : 'Județ';
  const title = byCounty ? 'Companii după județ' : 'Companii după formă juridică';
  const selected = filters.selected_group;
  const tableRows = selected ? groups.filter(([value]) => value === selected.value) : groups;

  return <>
    <div className="flow between analysis-heading">
      <h1>{saved ? 'Vizualizare salvată' : 'Analiză ONRC'}</h1>
      {!saved && load.state === 'success' && edition && <SaveAnalysis
        key={JSON.stringify([version, filters])} version={version} filters={filters} signedIn={signedIn} onSignOut={onSignOut} />}
    </div>
    {!saved && editions.length > 0 && <div className="panel filters analysis-filters">
      <label>Ediție
        <select name="version" value={version} onChange={event => {
          setVersion(event.currentTarget.value);
          setFilters({ ...filters, filter_value: null, selected_group: null });
        }}>
          {editions.map(item => <option value={item.version_id} key={item.version_id}>
            {formatDate(item.edition)}{editions.some(other => other !== item && other.edition === item.edition) && ` · ${item.version_id.slice(0, 8)}`}
          </option>)}
        </select>
      </label>
      <label>Grupează după
        <select name="group_by" value={filters.group_by} onChange={event => {
          const group_by = event.currentTarget.value === 'county' ? 'county' : 'legal_form';
          setFilters({ group_by, filter_value: null, selected_group: null });
        }}><option value="legal_form">Formă juridică</option><option value="county">Județ</option></select>
      </label>
      <label>{filterLabel}
        <select name="filter_value" value={filters.filter_value ?? ''} disabled={load.state !== 'success'} onChange={event => {
          setFilters({ ...filters, filter_value: event.currentTarget.value || null, selected_group: null });
        }}><option value="">Toate</option>{options.map(value => <option key={value}>{value}</option>)}</select>
      </label>
    </div>}
    {!edition && <Notice state="empty" title="Nu este disponibilă ediția selectată" />}
    {edition && load.state === 'loading' && <Notice state="loading" title="Se încarcă datele agregate" />}
    {edition && load.state === 'error' && <Notice state="error" title="Analiza nu s-a încărcat" retry={retry} error={load.error} />}
    {load.state === 'success' && groups.length === 0 && <Notice state="empty" title="Nu sunt companii în selecție" />}
    {edition && groups.length > 0 && <section className="panel analysis-chart" aria-labelledby="chart-title">
      <h2 id="chart-title">{title}</h2>
      <p className="muted">{formatDate(edition.edition)} · <SourceLink source={edition.source} edition={edition.edition} />
        {filters.filter_value && <> · {filterLabel} {filters.filter_value}</>}
      </p>
      <div className="analysis-bars" role="group" aria-labelledby="chart-title">
        {groups.map(([value, count]) => {
          const label = groupLabel(value);
          const formatted = numberFormat.format(count);
          const active = selected !== null && selected.value === value;
          return <button type="button" className="analysis-bar" key={JSON.stringify(value)}
            aria-label={`${label}, ${formatted} ${count === 1 ? 'firmă' : 'firme'}`} aria-pressed={active} disabled={Boolean(saved)}
            onClick={() => setFilters({ ...filters, selected_group: active ? null : { value } })}>
            <span>{label}</span>
            <svg aria-hidden="true" viewBox="0 0 100 8" preserveAspectRatio="none"><rect width={count / maximum * 100} height="8" /></svg>
            <b>{formatted}</b>
          </button>;
        })}
      </div>
      <details>
        <summary>Vezi datele</summary>
        <table className="comparison">
          <thead><tr><th scope="col">Grup</th><th scope="col">Companii</th></tr></thead>
          <tbody>{tableRows.map(([value, count]) => <tr key={JSON.stringify(value)}>
            <th scope="row">{groupLabel(value)}</th><td>{numberFormat.format(count)}</td>
          </tr>)}</tbody>
        </table>
      </details>
    </section>}
  </>;
}
