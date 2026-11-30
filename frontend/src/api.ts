import { useEffect, useState } from 'react';

export type Source = { url: string; license: string };
export type Edition = {
  version_id: string;
  edition: string;
  source: Source;
  counts: { accepted_records: number | null };
  current: boolean;
};
export type Company = {
  euid: string;
  cui: string | null;
  registration: string | null;
  name: string | null;
  legal_form: string | null;
  county: string | null;
  locality: string | null;
  registration_date: string | null;
};
export type Choices = {
  version_id: string;
  legal_forms: string[];
  counties: string[];
  localities: string[];
};
export type Page = { version_id: string; total: number | null; items: Company[]; next_cursor: string | null };
export type Observed = {
  status: 'present' | 'absent' | 'unavailable';
  version_id: string | null;
  source: Source | null;
  valid_from: string | null;
  valid_to: string | null;
  company: Company | null;
};
export type DiffRow = {
  euid: string;
  change_type: 'added' | 'removed' | 'modified' | 'unchanged';
  previous: Company | null;
  current: Company | null;
  changed_fields: string[];
};
export type DiffPage = { items: DiffRow[]; next_cursor: string | null };
export type DiffFilter = 'changed' | 'added' | 'removed' | 'modified';
export type DiffSummary = {
  previous_version_id: string;
  current_version_id: string;
  added: number;
  removed: number;
  modified: number;
};
export type SavedSearch = {
  kind: 'search';
  slug: string;
  version_id: string;
  filters: Record<string, string | null>;
};
export type AnalysisFilters = {
  group_by: 'county' | 'legal_form';
  filter_value: string | null;
  selected_group: { value: string | null } | null;
};
export type SavedAnalysis = {
  kind: 'analysis';
  slug: string;
  version_id: string;
  filters: AnalysisFilters;
};
export type SavedView = SavedSearch | SavedAnalysis;
export type CountyCount = { county: string | null; legal_form: string | null; count: number };

export class ApiError extends Error {
  constructor(public status: number, public retryAt: number) {
    super('Cererea către CompanyWatch a eșuat.');
  }
}

export function endpoint(path: string, values: Record<string, string | undefined> = {}) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value) search.set(key, value);
  }
  return search.size ? `${path}?${search}` : path;
}

export function comparisonHref(from?: string, to?: string, changeType?: DiffFilter) {
  return endpoint('/editii', { from, to, change_type: changeType });
}

export function safeSource(url: string) {
  try {
    const parsed = new URL(url);
    return ['http:', 'https:'].includes(parsed.protocol) ? parsed.href : undefined;
  } catch {
    return undefined;
  }
}

async function apiResponse(path: string, init?: RequestInit) {
  const response = await fetch(path, init);
  if (!response.ok) {
    const delay = response.status === 429 ? Number(response.headers.get('Retry-After')) || 0 : 0;
    throw new ApiError(response.status, Date.now() + delay * 1000);
  }
  return response;
}

export async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await apiResponse('/api/web/v1' + path, { signal });
  return response.json() as Promise<T>;
}

export type OperatorRole = 'curator' | 'admin';
export type Operator = { email: string; role: OperatorRole };

export function operatorRequest(path: string, body?: object, options?: RequestInit) {
  return apiResponse('/api/v1' + path, {
    ...(body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
    ...options,
  });
}

export async function readOperator<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await operatorRequest(path, undefined, { signal });
  return response.json() as Promise<T>;
}

export type Load<T> =
  | { state: 'loading' }
  | { state: 'success'; data: T }
  | { state: 'error'; error: unknown };

export function useRead<T>(path: string | null, wait = 0, readData = read<T>) {
  const [attempt, setAttempt] = useState(0);
  const key = `${path}#${attempt}`;
  const [response, setResponse] = useState<{ key: string; value: Load<T> }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      readData(path, controller.signal).then(
        data => {
          if (!controller.signal.aborted) setResponse({ key, value: { state: 'success', data } });
        },
        error => {
          if (!controller.signal.aborted) setResponse({ key, value: { state: 'error', error } });
        },
      );
    }, wait);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [key, path, readData, wait]);
  const load: Load<T> = response?.key === key ? response.value : { state: 'loading' };
  return { load, retry: () => setAttempt(value => value + 1) };
}

const dateFormat = new Intl.DateTimeFormat('ro-RO', { timeZone: 'UTC', dateStyle: 'short' });
export const numberFormat = new Intl.NumberFormat('ro-RO');
export function formatDate(date: string | null) {
  return date ? dateFormat.format(new Date(date + 'T00:00:00Z')) : 'Indisponibil';
}
