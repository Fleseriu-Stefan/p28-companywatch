import { useState } from 'react';
import { changeLabels, companyFields, FieldValue, registryPresenceLabel } from './CompanyPage';
import { comparisonHref, endpoint, formatDate, numberFormat, read, useRead, type DiffPage, type DiffRow, type Edition } from './api';
import { Notice, SourceLink } from './components';

const filters = [
  ['changed', 'Toate schimbările'], ['modified', 'Modificate'], ['added', 'Apărute'], ['removed', changeLabels.removed],
] as const;

function ChangeRows({ row, before, after }: { row: DiffRow; before: Edition; after: Edition }) {
  const company = row.current ?? row.previous;
  const version = row.current ? after : before;
  const fields = companyFields.filter(([field]) => row.changed_fields.includes(field));
  const rows = fields.length ? fields : [[null, registryPresenceLabel]] as const;
  const label = row.change_type;
  return <tbody className="changelog-row" role="rowgroup">
    {rows.map(([field, name], index) => <tr role="row" key={name}>
      {index === 0 && <>
        <th scope="rowgroup" role="rowheader" data-label="Firmă" rowSpan={rows.length}>
          <a href={endpoint(`/firma/${encodeURIComponent(row.euid)}`, { version: version.version_id })}>
            {company?.name ?? 'Denumire indisponibilă'}
          </a>
          <small>{row.euid}</small>
        </th>
        <td role="cell" data-label="Schimbare" rowSpan={rows.length}><span className={`badge ${label === 'modified' ? 'changed' : label}`}>{changeLabels[label]}</span></td>
      </>}
      <td role="cell" data-label="Câmp">{name}</td>
      <td role="cell" data-label={formatDate(before.edition)}>
        {field ? <FieldValue field={field} company={row.previous} /> : row.previous ? 'Da' : 'Nu'}
      </td>
      <td role="cell" data-label={formatDate(after.edition)}>
        {field ? <FieldValue field={field} company={row.current} /> : row.current ? 'Da' : 'Nu'}
      </td>
    </tr>)}
  </tbody>;
}

export function Changelog({ editions, current, query }: { editions: Edition[]; current?: Edition; query: URLSearchParams }) {
  const to = query.get('to');
  const from = query.get('from');
  const after = to ? editions.find(edition => edition.version_id === to) : current ?? editions.at(-1);
  const before = from ? editions.find(edition => edition.version_id === from)
    : after && editions.filter(edition => edition.edition < after.edition).at(-1);
  const filter = filters.find(([value]) => value === query.get('change_type'))?.[0] ?? 'changed';
  const valid = before && after && before.edition < after.edition;
  const diffPath = valid ? `/versions/${before.version_id}/diff/${after.version_id}` : null;
  const { load, retry } = useRead<DiffPage>(diffPath ? endpoint(diffPath, { change_type: filter }) : null);
  const [pages, setPages] = useState<DiffPage[]>([]);
  const [paging, setPaging] = useState(false);
  const [pagingError, setPagingError] = useState<{ error: unknown }>();
  const first = load.state === 'success' ? load.data : null;
  const rows = first ? [first, ...pages].flatMap(page => page.items) : [];
  const cursor = (pages.at(-1) ?? first)?.next_cursor;

  async function loadMore() {
    if (!diffPath || !cursor || paging) return;
    setPaging(true);
    setPagingError(undefined);
    try {
      const page = await read<DiffPage>(endpoint(diffPath, { change_type: filter, cursor }));
      setPages(existing => [...existing, page]);
    } catch (error) {
      setPagingError({ error });
    } finally {
      setPaging(false);
    }
  }

  function editionSelect(name: 'from' | 'to', label: string, edition?: Edition) {
    return <div>
      <label>{label}
        <select name={name} defaultValue={edition?.version_id ?? ''} required>
          <option value="">Alege ediția</option>
          {editions.map(item => <option value={item.version_id} key={item.version_id}>
            {formatDate(item.edition)}{editions.some(other => other !== item && other.edition === item.edition) && ` · ${item.version_id.slice(0, 8)}`}
          </option>)}
        </select>
      </label>
      {edition && <small><SourceLink source={edition.source} edition={edition.edition} /></small>}
    </div>;
  }

  return <>
    <h1>Compară ediții</h1>
    <p className="muted">Explorează schimbările observate între două ediții publicate.</p>
    <form className="flow pair panel changelog-pair" action="/editii">
      {editionSelect('from', 'Ediția anterioară', before)}
      <span aria-hidden="true">→</span>
      {editionSelect('to', 'Ediția curentă', after)}
      <input type="hidden" name="change_type" value={filter} />
      <button type="submit" disabled={editions.length < 2}>Compară</button>
    </form>
    {!before || !after ? <Notice state="empty" title="Alege două ediții publicate" />
      : !valid ? <Notice state="error" title="Alege ediții în ordine cronologică">Ediția anterioară trebuie să fie mai veche.</Notice>
        : <>
          <div className="flow" role="group" aria-label="Filtre după tipul schimbării">
            {filters.map(([value, label]) => <a className="button chip" key={value}
              aria-current={value === filter ? 'true' : undefined}
              href={comparisonHref(before.version_id, after.version_id, value)}>{label}</a>)}
          </div>
          {load.state === 'loading' && <Notice state="loading" title="Comparăm cele două ediții" />}
          {load.state === 'error' && <Notice state="error" title="Comparația nu s-a încărcat" retry={retry} error={load.error} />}
          {first && rows.length === 0 && <Notice state="empty" title="Nicio schimbare în selecție" />}
          {rows.length > 0 && <section className="panel changelog-results">
            <h2>Schimbări în registru</h2>
            <p className="muted">{changeLabels.removed} = firma nu mai apare în exportul ONRC. Motivul (radiere, dizolvare, lichidare) nu este inclus în fișierul sursă OD_FIRME.CSV; se verifică pe site-ul ONRC.</p>
            <table className="comparison changelog-table" role="table" aria-label="Schimbări în registru">
              <thead role="rowgroup"><tr role="row">
                {['Firmă', 'Schimbare', 'Câmp', formatDate(before.edition), formatDate(after.edition)].map(label =>
                  <th role="columnheader" scope="col" key={label}>{label}</th>)}
              </tr></thead>
              {rows.map(row => <ChangeRows key={row.euid} row={row} before={before} after={after} />)}
            </table>
            <div className="flow between pager">
              <small role="status">Firme afișate: {numberFormat.format(rows.length)}</small>
              {cursor && !pagingError && <button type="button" onClick={loadMore} disabled={paging}>
                {paging ? 'Se încarcă…' : 'Încarcă următoarele'}
              </button>}
            </div>
            {pagingError && <Notice state="error" title="Pagina următoare nu s-a încărcat" retry={loadMore} error={pagingError.error} />}
          </section>}
        </>}
  </>;
}
