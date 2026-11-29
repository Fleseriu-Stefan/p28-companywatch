import { useState, type FormEvent } from 'react';
import { ApiError, comparisonHref, endpoint, formatDate, numberFormat, operatorRequest, read, useRead, type Choices, type DiffSummary, type Edition, type Page, type SavedSearch } from './api';
import { Filters, Icon, Notice, Pending, SearchForm, SourceLink } from './components';

type RegistryProps = { editions: Edition[]; selected?: Edition; query: URLSearchParams };

export function Start({ editions, selected, query }: RegistryProps) {
  const choices = useRead<Choices>(selected ? endpoint('/company-filters', { version: selected.version_id }) : null);
  const { load, retry } = useRead<{ comparison: DiffSummary | null }>('/diff/summary');
  const summary = load.state === 'success' ? load.data.comparison : null;
  const previous = editions.find(edition => edition.version_id === summary?.previous_version_id);
  const current = editions.find(edition => edition.version_id === summary?.current_version_id);
  const max = Math.max(1, previous?.counts.accepted_records ?? 0, current?.counts.accepted_records ?? 0);
  return <>
    <section className="hero">
      <h1>Verifică o firmă înainte să semnezi cu ea.</h1>
      <p className="muted">Caută în exporturile oficiale ale Registrului Comerțului și vezi dacă firma și-a schimbat numele, sediul sau a dispărut între ediții.</p>
      <SearchForm choices={choices.load.state === 'success' ? choices.load.data : undefined}
        initial={query} diff={summary} loadingChanges={load.state === 'loading'} />
      {choices.load.state === 'error' && <Notice state="error" title="Filtrele nu s-au încărcat" retry={choices.retry} error={choices.load.error} />}
    </section>
    <section className="summary-grid">
      <div><h2>Ce s-a schimbat în ultimul export</h2>
        <p className="muted">Comparăm fiecare ediție ONRC cu cea dinainte, firmă cu firmă.</p>
        {summary
          ? <a className="button" href={comparisonHref(summary.previous_version_id, summary.current_version_id)}>Vezi toate modificările</a>
          : <Pending>Vezi toate modificările</Pending>}
      </div>
      {load.state === 'loading' && <Notice state="loading" title="Pregătim rezumatul edițiilor" />}
      {load.state === 'error' && <Notice state="error" title="Rezumatul nu s-a încărcat" retry={retry} error={load.error} />}
      {load.state === 'success' && !summary && <Notice state="empty" title="Nu sunt ediții de comparat">Rezumatul apare când sunt disponibile două ediții.</Notice>}
      {summary && <div className="bars" role="status">
        {[previous, current].map((version, index) => {
          const count = version?.counts.accepted_records;
          const title = index === 0 ? 'Ediția anterioară' : 'Ediția curentă';
          return <div key={title}>
            <div className="flow between"><span>{version ? `Ediția din ${formatDate(version.edition)}` : title}</span>
              <b>{count == null ? 'Indisponibil' : `${numberFormat.format(count)} firme`}</b>
            </div>
            {count != null && <div className="track" aria-hidden="true"><div className={`bar${index === 0 ? ' previous' : ''}`} style={{ width: `${count / max * 100}%` }} /></div>}
          </div>;
        })}
        <div className="flow totals">
          <span><b className="added">+{numberFormat.format(summary.added)}</b> apărute</span>
          <span><b className="removed">−{numberFormat.format(summary.removed)}</b> dispărute</span>
          <span><b className="changed">{numberFormat.format(summary.modified)}</b> modificate</span>
        </div>
      </div>}
    </section>
  </>;
}

const sorts = [
  ['name', 'Denumire, A–Z'], ['registration_date', 'Data înmatriculării'],
  ['cui_asc', 'CUI, crescător'], ['cui_desc', 'CUI, descrescător'],
] as const;
const pageSize = '6';

export function Results({ selected, query, signedIn, onSignOut }: RegistryProps & { signedIn: boolean; onSignOut: () => void }) {
  const sort = sorts.find(([value]) => value === query.get('sort'))?.[0] ?? 'name';
  const search = (query.get('q') ?? '').trim();
  const isCui = /^\d+$/.test(search);
  const selection = {
    version: selected?.version_id,
    name: isCui ? undefined : search,
    cui: isCui ? search : undefined,
    legal_form: query.get('form') ?? undefined,
    county: query.get('county') ?? undefined,
    locality: query.get('locality') ?? undefined,
    sort,
  };
  const searchParams = {
    ...selection,
    limit: pageSize,
    include_total: 'true',
  };
  const { load, retry } = useRead<Page>(selected ? endpoint('/companies', searchParams) : null);
  const choices = useRead<Choices>(selected ? endpoint('/company-filters', { version: selected.version_id }) : null);
  const [appended, setAppended] = useState<Page[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [pagingError, setPagingError] = useState<{ error: unknown }>();
  const [saving, setSaving] = useState(false);
  const [savedHref, setSavedHref] = useState('');
  const [saveError, setSaveError] = useState('');
  const first = load.state === 'success' ? load.data : null;
  const visible = first ? [first, ...appended].flatMap(page => page.items) : [];
  const cursor = (appended.at(-1) ?? first)?.next_cursor;
  const navigation = new URLSearchParams(query);
  if (selected) navigation.set('version', selected.version_id);
  async function loadMore() {
    if (!selected || !cursor || loadingMore) return;
    if (pagingError?.error instanceof ApiError && Date.now() < pagingError.error.retryAt) return;
    setLoadingMore(true);
    setPagingError(undefined);
    try {
      const page = await read<Page>(endpoint('/companies', { ...searchParams, cursor }));
      setAppended(pages => [...pages, page]);
    } catch (error) {
      setPagingError({ error });
    } finally {
      setLoadingMore(false);
    }
  }
  function submitFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = new URLSearchParams();
    for (const [name, value] of new FormData(event.currentTarget)) if (value) next.set(name, String(value));
    location.assign('/rezultate?' + next);
  }
  async function saveSearch() {
    if (!selected || saving) return;
    setSaving(true);
    setSaveError('');
    try {
      const response = await operatorRequest('/saved-views', {
        kind: 'search', version_id: selected.version_id,
        filters: { q: search || undefined, form: searchParams.legal_form || undefined,
          county: searchParams.county || undefined, locality: searchParams.locality || undefined, sort },
      });
      const saved: SavedSearch = await response.json();
      setSavedHref(`/v/${encodeURIComponent(saved.slug)}`);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        onSignOut();
        setSaveError('Sesiunea a expirat. Autentifică-te pentru a salva căutarea.');
      } else setSaveError('Căutarea nu a putut fi salvată. Încearcă din nou.');
    } finally {
      setSaving(false);
    }
  }
  return <section>
    <form action="/rezultate" onSubmit={submitFilters}>
      <input type="hidden" name="q" value={search} />
      {selected && <input type="hidden" name="version" value={selected.version_id} />}
      <div className="flow results-head">
        <div><h1>Rezultatele căutării</h1>
          {selected && <p className="muted">Ediția din {formatDate(selected.edition)} · <SourceLink source={selected.source} edition={selected.edition} /></p>}
        </div>
        <div className="flow"><label className="flow"><small>Sortează</small><select name="sort" defaultValue={sort} onChange={event => event.currentTarget.form?.requestSubmit()}>
          {sorts.map(([value, label]) => <option value={value} key={value}>{label}</option>)}
        </select></label>
        {first
          ? <a className="button" href={endpoint('/api/web/v1/companies/export.csv', selection)} download>Exportă CSV</a>
          : <Pending>Exportă CSV</Pending>}
        {first && <a className="button" href={endpoint('/api/web/v1/companies/export.xlsx', selection)} download>Exportă XLSX</a>}
        {signedIn && selected && first && !savedHref && <button type="button" onClick={saveSearch} disabled={saving}>
          {saving ? 'Se salvează…' : 'Salvează căutarea'}
        </button>}
        {savedHref && <a className="button" href={savedHref}>Deschide căutarea salvată</a>}</div>
      </div>
      <details open={query.has('form') || query.has('county') || query.has('locality') || undefined}>
        <summary>Adaugă filtru</summary>
        <Filters initial={query} choices={choices.load.state === 'success' ? choices.load.data : undefined} />
        <button className="button">Aplică filtrele</button>
      </details>
    </form>
    {saveError && <p role="alert">{saveError}</p>}
    {selected && choices.load.state === 'error' && <Notice state="error" title="Filtrele nu s-au încărcat" retry={choices.retry} error={choices.load.error} />}
    {!selected && <Notice state="empty" title="Nu este disponibilă ediția selectată"><a href="/">Revino la căutare</a></Notice>}
    {selected && load.state === 'loading' && <Notice state="loading" title="Pregătim rezultatele căutării" />}
    {selected && load.state === 'error' && <Notice state="error" title="Rezultatele nu s-au încărcat" retry={retry} error={load.error} />}
    {first && !visible.length && <Notice state="empty" title="Nicio firmă găsită">Încearcă o altă denumire, un CUI sau alte filtre.</Notice>}
    {visible.length > 0 && <>
      <div className="panel result-panel">
        {visible.map(company => <a className="result" key={company.euid} href={`/firma/${encodeURIComponent(company.euid)}?${navigation}`}>
          <span><span className="result-name">{company.name ?? 'Denumire indisponibilă'}</span>
            <small>{company.cui ? `CUI ${company.cui}` : 'CUI indisponibil'}{company.legal_form && ` · ${company.legal_form}`}</small>
          </span>
          <span className="muted">{company.county ?? 'Indisponibil'}</span>
          <span className="change-note"><small>Localitate</small>{company.locality ?? 'Indisponibil'}</span>
          <Icon name="next" extra="go" />
        </a>)}
      </div>
      <div className="flow between pager">
        <small role="status">Afișate {numberFormat.format(visible.length)}{first?.total != null && ` din ${numberFormat.format(first.total)}`}</small>
        {cursor && !pagingError && <button type="button" onClick={loadMore} disabled={loadingMore}>{loadingMore ? 'Se încarcă…' : 'Încarcă următoarele'}</button>}
      </div>
      {pagingError && <Notice state="error" title="Pagina următoare nu s-a încărcat" retry={loadMore} error={pagingError.error} />}
    </>}
  </section>;
}
