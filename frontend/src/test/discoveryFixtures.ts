import type { DiscoveryProvider, Job, Product, RunDetail } from '../types';

// Synthetic fixtures only; these are never imported by the application.
export const activeProduct: Product = {
  id: 'product-test', name: 'Test granite slabs', category: 'Granite', description: '',
  variety: '', finish: '', target_countries: ['IN', 'GB'], search_keywords: ['granite slabs', 'stone importer'],
  status: 'active', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
};

export const discoveryProvider: DiscoveryProvider = {
  name: 'DuckDuckGo HTML', enabled: true, requires_key: false,
  terms_url: 'https://duckduckgo.com/terms', limitations: 'Free search may be blocked or incomplete.',
  worker_status: 'running',
};

export const queuedRun: RunDetail = {
  id: 'run-test', product_id: activeProduct.id, product_name: activeProduct.name,
  countries: ['IN', 'GB'], keywords: activeProduct.search_keywords,
  queries: [{ country: 'IN', query: 'granite slabs India companies' }, { country: 'GB', query: 'granite slabs UK companies' }],
  provider: 'DuckDuckGo HTML', status: 'queued', max_candidates_per_country: 5,
  created_at: '2026-01-01T00:00:00Z',
  counts: { candidates: 0, collected: 0, rejected: 0, failed: 0, duplicates: 0, searches_done: 0, searches_total: 2 },
  candidates: [], jobs: [],
};

export const searchJob: Job = {
  id: 'search-test', kind: 'search_product', status: 'succeeded', url: null, country: 'GB',
  discovery_run_id: queuedRun.id, candidate_id: null, payload: { query: 'granite slabs UK companies' },
  attempts: 1, records_processed: 2, records_successful: 2, records_failed: 0,
  error: null, buyer_id: null, created_at: '2026-01-01T00:00:00Z', started_at: null, finished_at: null,
};