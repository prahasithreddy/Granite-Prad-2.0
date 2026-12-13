import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthContext } from '../auth/context';
import { setCsrfToken } from '../../lib/api';
import { activeProduct, discoveryProvider, queuedRun, searchJob } from '../../test/discoveryFixtures';
import type { DiscoveryProvider, Job, Product, Role, RunDetail } from '../../types';
import { DiscoveryPage } from './DiscoveryPage';

const fetchMock = vi.fn<typeof fetch>();
const acknowledgment = 'I understand these are public business contacts found online, not verified buyers. I will check their accuracy before contacting them.';

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function mockApi({ products = [activeProduct], provider = discoveryProvider, runs = [], jobs = [], postError }: {
  products?: Product[];
  provider?: DiscoveryProvider;
  runs?: RunDetail[];
  jobs?: Job[];
  postError?: string;
} = {}) {
  fetchMock.mockImplementation(async (url, options) => {
    const path = String(url).replace('/api/v1', '');
    if (options?.method === 'POST' && path === '/discovery/runs') {
      return postError ? json({ detail: postError }, 422) : json(queuedRun, 202);
    }
    if (path === '/products') return json(products);
    if (path === '/discovery/provider') return json(provider);
    if (path === '/discovery/runs') return json(runs);
    if (path === '/jobs') return json(jobs);
    const run = [...runs, queuedRun].find((item) => path === `/discovery/runs/${item.id}`);
    if (run) return json(run);
    throw new Error(`Unexpected request: ${path}`);
  });
}

function renderDiscovery(role: Role = 'admin') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <AuthContext.Provider value={{
          session: { id: 'user-test', email: 'user@example.test', role, csrf_token: 'test-token' },
          loading: false, error: null, refresh: vi.fn(), login: vi.fn(), logout: vi.fn(),
        }}>
          <DiscoveryPage />
        </AuthContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const posts = () => fetchMock.mock.calls.filter(([, options]) => options?.method === 'POST');

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal('fetch', fetchMock);
  setCsrfToken('test-token');
});

describe('product-led discovery', () => {
  it('lists only active products, defaults to both countries and five companies, and has no URL input', async () => {
    mockApi({ products: [activeProduct, { ...activeProduct, id: 'draft', name: 'Draft granite', status: 'draft' }, { ...activeProduct, id: 'archived', name: 'Archived granite', status: 'archived' }] });
    const user = userEvent.setup();
    const { container } = renderDiscovery();
    const select = await screen.findByLabelText('Product');
    expect(within(select).getAllByRole('option')).toHaveLength(2);
    expect(screen.queryByRole('option', { name: /Draft|Archived/ })).not.toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'India' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'United Kingdom' })).toBeChecked();
    expect(screen.getByRole('spinbutton')).toHaveValue(5);
    expect(screen.getByRole('spinbutton')).toHaveAttribute('min', '1');
    expect(screen.getByRole('spinbutton')).toHaveAttribute('max', '25');
    expect(container.querySelector('input[type="url"], input[name="url"]')).toBeNull();
    await user.selectOptions(select, activeProduct.id);
    expect(screen.getByText('granite slabs')).toBeInTheDocument();
    expect(screen.getByText('stone importer')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: acknowledgment })).toBeRequired();
    expect(screen.getByText(/results may be incomplete/)).toBeInTheDocument();
  });

  it.each(['IN', 'GB'] as const)('honors product restrictions and submits only %s', async (country) => {
    mockApi({ products: [{ ...activeProduct, target_countries: [country] }] });
    const user = userEvent.setup();
    renderDiscovery('analyst');
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    const india = screen.getByRole('checkbox', { name: /India/ });
    const uk = screen.getByRole('checkbox', { name: /United Kingdom/ });
    expect(country === 'IN' ? india : uk).toBeChecked();
    expect(country === 'IN' ? uk : india).not.toBeChecked();
    expect(country === 'IN' ? uk : india).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: acknowledgment }));
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(JSON.parse(String(posts()[0]?.[1]?.body))).toEqual({ product_id: activeProduct.id, countries: [country], max_candidates_per_country: 5, industries: ['importer distributor', 'wholesaler trader'], policy_acknowledged: true });
  });

  it('requires at least one market and allows choosing a single market from both', async () => {
    mockApi();
    const user = userEvent.setup();
    renderDiscovery();
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    await user.click(screen.getByRole('checkbox', { name: 'India' }));
    await user.click(screen.getByRole('checkbox', { name: 'United Kingdom' }));
    expect(screen.getByRole('button', { name: 'Find companies' })).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: 'United Kingdom' }));
    await user.click(screen.getByRole('checkbox', { name: acknowledgment }));
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(JSON.parse(String(posts()[0]?.[1]?.body)).countries).toEqual(['GB']);
  });

  it.each(['1', '25'])('accepts the company limit boundary %s', async (limit) => {
    mockApi();
    const user = userEvent.setup();
    renderDiscovery();
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    await user.clear(screen.getByRole('spinbutton'));
    await user.type(screen.getByRole('spinbutton'), limit);
    await user.click(screen.getByRole('checkbox', { name: acknowledgment }));
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(JSON.parse(String(posts()[0]?.[1]?.body)).max_candidates_per_country).toBe(Number(limit));
  });

  it.each(['', '0', '26', '1.5'])('rejects an invalid company limit: %j', async (limit) => {
    mockApi();
    const user = userEvent.setup();
    renderDiscovery();
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    await user.clear(screen.getByRole('spinbutton'));
    if (limit) await user.type(screen.getByRole('spinbutton'), limit);
    await user.click(screen.getByRole('checkbox', { name: acknowledgment }));
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    expect(screen.getByRole('spinbutton')).toBeInvalid();
    expect(posts()).toHaveLength(0);
  });

  it.each([{ products: [] }, { products: [{ ...activeProduct, status: 'draft' as const }] }])('explains how to prepare an empty or inactive catalogue', async ({ products }) => {
    mockApi({ products });
    renderDiscovery();
    expect(await screen.findByText('An active product is needed')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to Products' })).toHaveAttribute('href', '/products');
    expect(screen.getByText(/create or activate a product with relevant search keywords/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Find companies' })).not.toBeInTheDocument();
  });

  it.each([
    { ...activeProduct, search_keywords: [] },
    { ...activeProduct, target_countries: ['XX'] },
  ])('blocks an active product missing usable discovery configuration: %j', async (product) => {
    mockApi({ products: [product] });
    const user = userEvent.setup();
    renderDiscovery();
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    expect(screen.getByRole('button', { name: 'Find companies' })).toBeDisabled();
    expect(screen.getByRole('link', { name: /Manage product\/category/ })).toHaveAttribute('href', '/products');
  });

  it('warns when the worker is offline without claiming runs are progressing', async () => {
    mockApi({ provider: { ...discoveryProvider, worker_status: 'offline' } });
    renderDiscovery();
    expect(await screen.findByRole('alert')).toHaveTextContent("background helper isn't running");
    expect(screen.getByRole('alert')).toHaveTextContent("won't make progress until it starts");
    await userEvent.setup().click(screen.getByText('Show technical details'));
    expect(screen.getByRole('link', { name: /Provider terms/ })).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it('disables creation when the search provider is disabled', async () => {
    mockApi({ provider: { ...discoveryProvider, enabled: false } });
    const user = userEvent.setup();
    renderDiscovery();
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    expect(screen.getByRole('alert')).toHaveTextContent("Search is turned off");
    expect(screen.getByRole('button', { name: 'Find companies' })).toBeDisabled();
  });

  it('shows authoritative server validation errors without reporting success', async () => {
    mockApi({ postError: 'Selected countries are outside product target_countries' });
    const user = userEvent.setup();
    renderDiscovery();
    await user.selectOptions(await screen.findByLabelText('Product'), activeProduct.id);
    await user.click(screen.getByRole('checkbox', { name: acknowledgment }));
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Selected countries are outside product target_countries');
    expect(screen.queryByText(/Discovery run queued/)).not.toBeInTheDocument();
  });

  it.each(['viewer', 'sales'] as const)('lets %s review and select historical runs without creation controls', async (role) => {
    const historical = { ...queuedRun, id: 'historical', product_name: 'Historical granite', status: 'partial' as const };
    mockApi({ runs: [queuedRun, historical] });
    const user = userEvent.setup();
    renderDiscovery(role);
    await user.click(await screen.findByRole('button', { name: 'Historical granite' }));
    expect(await screen.findByRole('heading', { name: 'Historical granite' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Historical granite' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByRole('button', { name: 'Find companies' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Product')).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/products'))).toBe(false);
    expect(posts()).toHaveLength(0);
  });

  it('shows rejected candidates, visible reasons, safe sources, collected buyer links and blocked search errors', async () => {
    const candidate = {
      id: 'candidate-rejected', run_id: queuedRun.id, country: 'GB' as const,
      url: 'https://candidate.example.test', title: 'Test candidate', snippet: 'Search snippet only',
      search_query: 'granite importer UK', search_url: 'https://duckduckgo.com/?q=granite',
      status: 'rejected' as const, reason: 'Rejected by robots.txt', buyer_id: null, created_at: queuedRun.created_at,
    };
    const run: RunDetail = {
      ...queuedRun, status: 'partial',
      counts: { candidates: 3, collected: 1, rejected: 1, failed: 1, duplicates: 0, searches_done: 1, searches_total: 2 },
      candidates: [
        candidate,
        { ...candidate, id: 'collected', title: 'Collected candidate', status: 'collected', reason: 'Public page collected; intent unknown', buyer_id: 'buyer/test' },
        { ...candidate, id: 'unsafe', url: 'javascript:alert(1)', search_url: 'data:text/html,unsafe', title: 'Unsafe candidate', status: 'failed', reason: '' },
      ],
      jobs: [{ ...searchJob, status: 'failed', error: 'Search blocked by CAPTCHA; no bypass attempted' }],
    };
    mockApi({ runs: [run], jobs: [searchJob] });
    const user = userEvent.setup();
    renderDiscovery('viewer');
    await screen.findByText('Test candidate');
    for (const summary of screen.getAllByText(/Show why we found this|Show technical details/)) {
      await user.click(summary);
    }
    const reason = screen.getByText('Rejected by robots.txt');
    const rejected = within(reason.closest('li')!);
    expect(rejected.getByText('Not a match')).toBeInTheDocument();
    expect(rejected.getByText('United Kingdom')).toBeInTheDocument();
    expect(rejected.getByRole('link', { name: /Test candidate/ })).toHaveAttribute('href', new URL(candidate.url).href);
    expect(rejected.getByRole('link', { name: /Search source/ })).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.getByRole('link', { name: 'Review this buyer' })).toHaveAttribute('href', '/buyers/buyer%2Ftest');
    expect(screen.getAllByText('No valid source URL')).toHaveLength(2);
    expect(screen.getByText("This website couldn't be checked automatically.")).toBeInTheDocument();
    expect(screen.getByText('Search blocked by CAPTCHA; no bypass attempted')).toBeInTheDocument();
    expect(screen.getByRole('progressbar', { name: 'Search progress' })).toHaveAttribute('value', '1');
    expect(screen.getByRole('progressbar', { name: 'Search progress' })).toHaveAttribute('max', '2');
    expect(screen.getByText("Search didn't finish")).toBeInTheDocument();
  });

  it('polls runs, selected detail, provider and the general job queue every five seconds', async () => {
    mockApi({ runs: [queuedRun] });
    renderDiscovery('viewer');
    await screen.findByRole('region', { name: 'Selected discovery run' });
    const paths = ['/discovery/runs', `/discovery/runs/${queuedRun.id}`, '/discovery/provider', '/jobs'];
    const count = (path: string) => fetchMock.mock.calls.filter(([url]) => url === `/api/v1${path}`).length;
    expect(paths.map(count)).toEqual([1, 1, 1, 1]);
    await waitFor(() => expect(paths.map(count)).toEqual([2, 2, 2, 2]), { timeout: 6_500, interval: 100 });
  }, 8_000);
});