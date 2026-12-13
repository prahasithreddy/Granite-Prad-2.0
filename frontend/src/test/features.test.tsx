import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { AuthContext } from '../features/auth/context';
import { ProductsPage } from '../features/products/ProductsPage';
import { DiscoveryPage } from '../features/discovery/DiscoveryPage';
import { BuyersPage } from '../features/buyers/BuyersPage';
import { BuyerDetailPage } from '../features/buyers/BuyerDetailPage';
import { SettingsPage } from '../features/settings/SettingsPage';
import { ProductForm } from '../features/products/ProductForm';
import { BuyerForm } from '../features/buyers/BuyerForm';
import { ContactForm } from '../features/buyers/ContactForm';
import { Route, Routes } from 'react-router-dom';
import { setCsrfToken } from '../lib/api';
import { commaList, httpUrl } from '../lib/format';
import type { BuyerDetail, Product, Role } from '../types';
import { activeProduct, discoveryProvider, queuedRun } from './discoveryFixtures';

const fetchMock = vi.fn<typeof fetch>();
const emptyBuyer: BuyerDetail = {
  id: 'buyer-test', name: 'Test-only company', country: 'IN', website: null, domain: null,
  description: '', buyer_category: 'Unknown', activity_status: 'unknown', priority: 'D', quality_score: 0,
  verification_state: 'unknown', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
  contacts: [], evidence: [], matches: [], ai_summary: null,
  assessment: { priority: 'D', quality_score: 0, reasons: ['Insufficient evidence'], missing_fields: ['contacts'], outreach_ready: false },
};
const disabledSettings = { groq_enabled: false, groq_model: null, database: 'sqlite', outreach_enabled: false, version: 'test' };
function json(body: unknown) { return new Response(JSON.stringify(body), { status: 200 }); }
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); setCsrfToken('test-token'); });
function renderFeature(children: ReactNode, role: Role = 'admin') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const result = render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/buyers/buyer-test']}><AuthContext.Provider value={{ session: { id: 'test-user', email: 'test@example.test', role, csrf_token: 'test-token' }, loading: false, error: null, refresh: vi.fn(), login: vi.fn(), logout: vi.fn() }}>{children}</AuthContext.Provider></MemoryRouter></QueryClientProvider>);
  return { ...result, client };
}

describe('real-data feature boundaries', () => {
  it.each(['viewer', 'sales'] as const)('renders an empty catalogue without mutation controls for %s', async (role) => {
    fetchMock.mockResolvedValue(json([]));
    renderFeature(<ProductsPage />, role);
    expect(await screen.findByText('Your catalogue is ready to take shape')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Create product' })).not.toBeInTheDocument();
  });
  it('creates configurable products with only draft and IN/GB form defaults', async () => {
    fetchMock.mockResolvedValue(json({ id: 'new-test-product' }));
    const onClose = vi.fn();
    const user = userEvent.setup();
    renderFeature(<ProductForm onClose={onClose} />);
    expect(screen.getByLabelText('Status')).toHaveValue('draft');
    await user.type(screen.getByLabelText('Product name'), 'User-defined product');
    await user.type(screen.getByLabelText('Category'), 'Custom category');
    await user.type(screen.getByLabelText(/Search keywords/), 'cut stone, bespoke, cut stone');
    await user.click(screen.getByRole('button', { name: 'Create product' }));
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/products', expect.objectContaining({ method: 'POST', body: JSON.stringify({ name: 'User-defined product', category: 'Custom category', description: '', variety: '', finish: '', target_countries: ['IN', 'GB'], search_keywords: ['cut stone', 'bespoke'], status: 'draft' }) }));
  });
  it('patches only ProductInput fields and preserves configurable countries', async () => {
    const product: Product = { id: 'p-1', name: 'Test product', category: '', description: '', variety: '', finish: '', target_countries: ['FR'], search_keywords: [], status: 'active', created_at: '', updated_at: '' };
    fetchMock.mockResolvedValue(json(product));
    const user = userEvent.setup();
    renderFeature(<ProductForm product={product} onClose={vi.fn()} />);
    await user.click(screen.getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, options] = fetchMock.mock.calls[0]!;
    expect(url).toBe('/api/v1/products/p-1');
    expect(options?.method).toBe('PATCH');
    const body: unknown = JSON.parse(String(options?.body));
    expect(body).toMatchObject({ target_countries: ['FR'], status: 'active' });
    expect(body).not.toHaveProperty('id');
    expect(body).not.toHaveProperty('created_at');
  });
  it('requires research acknowledgment and starts product discovery for both markets without a URL', async () => {
    fetchMock.mockImplementation(async (url, options) => {
      if (options?.method === 'POST') return new Response(JSON.stringify(queuedRun), { status: 202 });
      if (String(url).endsWith('/products')) return json([activeProduct]);
      if (String(url).endsWith('/discovery/provider')) return json(discoveryProvider);
      if (String(url).endsWith(`/discovery/runs/${queuedRun.id}`)) return json(queuedRun);
      return json([]);
    });
    const user = userEvent.setup();
    renderFeature(<DiscoveryPage />);
    await screen.findByText('Nothing happening yet');
    expect(screen.queryByLabelText('Public website URL')).not.toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText('Product'), activeProduct.id);
    expect(screen.getByRole('checkbox', { name: 'India' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'United Kingdom' })).toBeChecked();
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    expect(fetchMock.mock.calls.some(([, options]) => options?.method === 'POST')).toBe(false);
    await user.click(screen.getByRole('checkbox', { name: /public business contacts found online/ }));
    await user.click(screen.getByRole('button', { name: 'Find companies' }));
    expect(await screen.findByText(/Started!/)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([, options]) => options?.method === 'POST');
    expect(call?.[0]).toBe('/api/v1/discovery/runs');
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ product_id: activeProduct.id, countries: ['IN', 'GB'], max_candidates_per_country: 5, industries: ['importer distributor', 'wholesaler trader'], policy_acknowledged: true });
    expect(screen.getByRole('checkbox', { name: /public business contacts found online/ })).not.toBeChecked();
    expect(await screen.findByRole('region', { name: 'Selected discovery run' })).toHaveTextContent('granite slabs India companies');
  });
  it('sends country, priority and debounced search filters to the buyer API', async () => {
    fetchMock.mockImplementation(async () => json([]));
    const user = userEvent.setup();
    renderFeature(<BuyersPage />);
    await screen.findByText('A clean slate for better intelligence');
    await user.selectOptions(screen.getByLabelText('Country'), 'GB');
    await user.selectOptions(screen.getByLabelText('Match quality'), 'B');
    await user.type(screen.getByLabelText('Search buyers'), 'stone & tile');
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith('/api/v1/buyers?q=stone+%26+tile&country=GB&priority=B', expect.anything()));
    expect(screen.getByText(/Up to 200 results/)).toBeInTheDocument();
  });
  it('requires source evidence for manual intake and submits Unknown category and nullable website', async () => {
    fetchMock.mockResolvedValue(json(emptyBuyer));
    const user = userEvent.setup();
    renderFeature(<BuyerForm onClose={vi.fn()} />);
    expect(screen.getByLabelText('Source URL')).toBeRequired();
    expect(screen.getByLabelText(/Source excerpt/)).toBeRequired();
    await user.type(screen.getByLabelText('Company name'), 'Sourced test company');
    await user.type(screen.getByLabelText('Source URL'), 'https://source.example.test');
    await user.type(screen.getByLabelText(/Source excerpt/), 'Exact source statement');
    await user.click(screen.getByRole('button', { name: 'Add buyer' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({ name: 'Sourced test company', country: 'IN', website: null, description: '', buyer_category: 'Unknown', source_url: 'https://source.example.test', source_excerpt: 'Exact source statement' });
  });
  it('never submits verified flags for contacts', async () => {
    fetchMock.mockResolvedValue(json({ id: 'test-contact' }));
    const user = userEvent.setup();
    renderFeature(<ContactForm buyerId="buyer-test" onClose={vi.fn()} />);
    await user.type(screen.getByLabelText('Email address'), 'public@example.test');
    await user.type(screen.getByLabelText('Source URL'), 'https://source.example.test/contact');
    await user.click(screen.getByRole('button', { name: 'Add contact' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(JSON.parse(String(fetchMock.mock.calls[0]?.[1]?.body))).toEqual({ name: '', email: 'public@example.test', role: '', source_url: 'https://source.example.test/contact' });
  });
  it('shows assessment reasons, blocks disabled AI, and handles absent products', async () => {
    fetchMock.mockImplementation(async (url) => json(String(url).endsWith('/settings') ? disabledSettings : emptyBuyer));
    renderFeature(<Routes><Route path="/buyers/:id" element={<BuyerDetailPage />} /></Routes>);
    expect(await screen.findByText('Insufficient evidence')).toBeInTheDocument();
    expect(screen.getByText('Email outreach available')).toBeInTheDocument();
    expect(screen.getByText('No product matches yet')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Write an AI note' })).toBeDisabled();
  });
  it('hides all buyer mutation controls for sales', async () => {
    fetchMock.mockImplementation(async (url) => json(String(url).endsWith('/settings') ? disabledSettings : emptyBuyer));
    renderFeature(<Routes><Route path="/buyers/:id" element={<BuyerDetailPage />} /></Routes>, 'sales');
    await screen.findByText('Insufficient evidence');
    expect(screen.queryByRole('button', { name: /Re-check this buyer|Add contact|Write an AI note|Refresh data/ })).not.toBeInTheDocument();
  });
  it('does not request the administrator audit endpoint for an analyst', async () => {
    fetchMock.mockResolvedValue(json(disabledSettings));
    renderFeature(<SettingsPage />, 'analyst');
    await screen.findByText('System architecture');
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith('/audit'))).toBe(false);
    expect(screen.queryByText('Audit trail')).not.toBeInTheDocument();
  });
});

describe('safe formatting', () => {
  it.each(['javascript:alert(1)', 'data:text/html,test', '/relative', 'not a url'])('rejects unsafe source link %s', (value) => expect(httpUrl(value)).toBeNull());
  it('allows only absolute HTTP(S) links', () => expect(httpUrl('https://example.test/source')).toBe('https://example.test/source'));
  it('normalizes configurable comma-separated lists', () => expect(commaList(' IN, GB, IN, , FR ')).toEqual(['IN', 'GB', 'FR']));
});