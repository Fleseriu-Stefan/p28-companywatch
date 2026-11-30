import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, comparisonHref, formatDate, numberFormat, safeSource, type Choices, type DiffSummary, type Edition, type Source } from './api';

const icons = {
  search: <><circle cx="11" cy="11" r="7" /><path d="m16 16 4 4" /></>,
  history: <><circle cx="12" cy="12" r="9" /><path d="M12 6v6l4 2" /></>,
  diff: <path d="M4 7h16l-4-4M20 17H4l4 4" />,
  chart: <path d="M4 20V10m6 10V4m6 16v-7m6 7H2" />,
  saved: <path d="M6 3h12v18l-6-4-6 4z" />,
  code: <path d="m8 8-4 4 4 4m8-8 4 4-4 4" />,
  theme: <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />,
  menu: <path d="M3 6h18M3 12h18M3 18h18" />,
  next: <path d="m9 6 6 6-6 6" />,
  down: <path d="m6 9 6 6 6-6" />,
  place: <><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2" /></>,
  edit: <path d="m4 16 12-12 4 4L8 20H4z" />,
};

export function Icon({ name, extra = '' }: { name: keyof typeof icons; extra?: string }) {
  return <svg className={`icon ${extra}`} viewBox="0 0 24 24" aria-hidden="true">{icons[name]}</svg>;
}

export function Pending({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <button className={className} type="button" disabled aria-disabled="true">
    {children} <small>în curând</small>
  </button>;
}

function NavItem({ name, symbol, href, current }: {
  name: string; symbol: keyof typeof icons; href: string; current?: boolean;
}) {
  return <a href={href} aria-current={current ? 'page' : undefined}><Icon name={symbol} />{name}</a>;
}

export function Shell({ screen, children, current, signedIn, query, account }: {
  screen: 'start' | 'results' | 'company' | 'changelog' | 'analysis' | 'saved-views' | 'company-visits' | 'data-documentation';
  children: ReactNode; current?: Edition; signedIn: boolean; query: URLSearchParams; account: ReactNode;
}) {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark');
  const [menuOpen, setMenuOpen] = useState(false);
  const headerRef = useRef<HTMLElement>(null);
  const menuRef = useRef<HTMLElement>(null);
  const menuToggle = useRef<HTMLButtonElement>(null);
  const closeMenu = useCallback(() => {
    setMenuOpen(false);
    menuToggle.current?.focus({ preventScroll: true });
  }, []);

  useLayoutEffect(() => {
    const header = headerRef.current;
    const menu = menuRef.current;
    const toggle = menuToggle.current;
    if (!menuOpen || !header || !menu || !toggle) return;

    // Keep the drawer below the sticky header, including the wrapped search row.
    const positionMenu = () => menu.style.setProperty('--menu-top', `${header.offsetHeight}px`);
    positionMenu();
    const observer = new ResizeObserver(positionMenu);
    observer.observe(header);

    menu.querySelector('a')?.focus({ preventScroll: true });
    const mobile = window.matchMedia('(max-width: 860px)');
    function onWidthChange() {
      if (!mobile.matches) closeMenu();
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeMenu();
      }
      if (event.key === 'Tab') {
        const controls = [toggle, ...menu.querySelectorAll<HTMLAnchorElement>('a[href]')];
        const index = controls.findIndex(control => control === document.activeElement);
        const step = event.shiftKey ? -1 : 1;
        event.preventDefault();
        controls[(index + step + controls.length) % controls.length].focus();
      }
    };
    mobile.addEventListener('change', onWidthChange);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      observer.disconnect();
      mobile.removeEventListener('change', onWidthChange);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [menuOpen, closeMenu]);

  function toggleTheme() {
    const theme = dark ? 'light' : 'dark';
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('companywatch-theme', theme);
    setDark(!dark);
  }
  return <>
    <a className="skip button" href="#content">Treci la conținut</a>
    <header id="header" ref={headerRef}><div className="header-inner">
      <button className="menu-toggle" type="button" ref={menuToggle}
        aria-label={menuOpen ? 'Închide meniul' : 'Deschide meniul'}
        aria-expanded={menuOpen} aria-controls="primary-navigation"
        onClick={() => menuOpen ? closeMenu() : setMenuOpen(true)}>
        <Icon name="menu" />
      </button>
      <a className="brand" href="/" aria-label="CompanyWatch, pagina de start">
        <span className="brand-mark" aria-hidden="true" /><span className="brand-name">CompanyWatch</span>
      </a>
      {screen !== 'start' && <SearchForm compact initial={query} />}
      <button className="theme" type="button" onClick={toggleTheme} aria-label="Temă întunecată" aria-pressed={dark}><Icon name="theme" /></button>
      {account}
    </div>
      {menuOpen && <div className="menu-backdrop" aria-hidden="true" onClick={closeMenu} />}
    </header>
    <div className="layout">
      <nav id="primary-navigation" aria-label="Navigare principală" ref={menuRef}
        data-menu-open={menuOpen || undefined} onClick={event => {
          if (menuOpen && event.target instanceof Element && event.target.closest('a[href]')) closeMenu();
        }}>
        <p>Companii</p>
        <NavItem name="Caută firme" symbol="search" href="/" current={screen === 'start' || screen === 'results' || screen === 'company'} />
        {signedIn && <NavItem name="Firme vizitate" symbol="history" href="/vizitate" current={screen === 'company-visits'} />}
        <p>Date ONRC</p>
        <NavItem name="Compară ediții" symbol="diff" href="/editii" current={screen === 'changelog'} />
        <NavItem name="Analiză" symbol="chart" href="/analiza" current={screen === 'analysis'} />
        <NavItem name="Vizualizări salvate" symbol="saved" href="/vizualizari" current={screen === 'saved-views'} />
        <p>Resurse</p>
        <NavItem name="API și surse" symbol="code" href="/despre-date" current={screen === 'data-documentation'} />
        {current && <span className="edition"><strong>Ediția curentă</strong>
          {formatDate(current.edition)}{current.counts.accepted_records != null && `, ${numberFormat.format(current.counts.accepted_records)} firme`}
        </span>}
      </nav>
      <main className={screen} id="content" tabIndex={-1}>{children}</main>
    </div>
  </>;
}

const fields = [
  ['form', 'Formă juridică', 'legal_forms'],
  ['county', 'Județ', 'counties'],
  ['locality', 'Localitate', 'localities'],
] as const;

export function Filters({ choices, initial }: { choices?: Choices; initial: URLSearchParams }) {
  const [selection, setSelection] = useState(() => Object.fromEntries(
    fields.map(([name]) => [name, initial.get(name) ?? '']),
  ));
  return <div className="filters">
    {fields.map(([name, label, key]) => {
      const selected = selection[name];
      const values = choices?.[key] ?? [];
      return <label key={name}>{label}
        <select name={name} value={selected} onChange={event => {
          setSelection({ ...selection, [name]: event.currentTarget.value });
        }}>
          <option value="">Toate</option>
          {selected && !values.includes(selected) && <option>{selected}</option>}
          {values.map(value => <option key={value}>{value}</option>)}
        </select>
      </label>;
    })}
  </div>;
}

export function SearchForm({ compact, choices, initial, diff, loadingChanges }: {
  compact?: boolean; choices?: Choices; initial: URLSearchParams; diff?: DiffSummary | null; loadingChanges?: boolean;
}) {
  const id = compact ? 'search-compact' : 'cauta';
  return <form role="search" action="/rezultate">
    <div className={compact ? 'search compact' : 'search big'}>
      <label className="sr-only" htmlFor={id}>Denumire sau CUI</label>
      <input name="q" id={id} type="search" defaultValue={initial.get('q') ?? ''} maxLength={255}
        placeholder={compact ? 'Denumire sau CUI' : 'Denumire sau CUI, de exemplu 50629610'} />
      <button className="primary">{compact ? 'Caută' : 'Caută în registru'}</button>
    </div>
    {!compact && <>
      <div className="flow chips"><span className="muted">Arată doar:</span>
        {([
          ['modified', 'Firmele modificate între ediții'],
          ['added', 'Firmele apărute'],
          ['removed', 'Firmele dispărute'],
        ] as const).map(([type, label]) => diff
          ? <a className="button chip" key={type} href={comparisonHref(diff.previous_version_id, diff.current_version_id, type)}>{label}</a>
          : <button className="chip" type="button" disabled aria-busy={loadingChanges} key={type}>
            {label} <small>{loadingChanges ? 'Se încarcă…' : 'Indisponibil'}</small>
          </button>)}
      </div>
      <details><summary>Filtre avansate</summary><Filters choices={choices} initial={initial} /></details>
    </>}
  </form>;
}

export function SourceLink({ source, edition }: { source: Source; edition?: string }) {
  const href = safeSource(source.url);
  return href
    ? <a href={href} aria-label={edition ? `Sursa ONRC · ${formatDate(edition)}` : undefined} title={source.license}>Sursa ONRC</a>
    : <span>Sursa ONRC</span>;
}

export function Notice({ state, title, children, retry, error }: {
  state: 'empty' | 'loading' | 'error'; title: string; children?: ReactNode; retry?: () => void; error?: unknown;
}) {
  const retryAt = error instanceof ApiError ? error.retryAt : 0;
  const [ready, setReady] = useState(() => Date.now() >= retryAt);
  useEffect(() => {
    const delayed = retryAt - Date.now();
    if (delayed <= 0) return;
    const timer = window.setTimeout(() => setReady(true), delayed);
    return () => window.clearTimeout(timer);
  }, [retryAt]);
  return <div className={`panel notice ${state}`} role={state === 'error' ? 'alert' : 'status'} aria-busy={state === 'loading' ? true : undefined}>
    <h3>{title}</h3>
    {children && <div className="muted">{children}</div>}
    {state === 'loading' && <div className="skeleton" aria-hidden="true"><span /><span /><span /></div>}
    {retry && <button type="button" onClick={retry} disabled={!ready}>Încearcă din nou</button>}
    {!ready && <p>Limita de cereri a fost atinsă. Reîncearcă după perioada indicată de server.</p>}
  </div>;
}
