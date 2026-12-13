import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReactNode } from 'react';
import { AuthContext } from '../features/auth/context';
import { DemandPage } from '../features/demand/DemandPage';
import { BuyersPage } from '../features/buyers/BuyersPage';
import { setCsrfToken } from '../lib/api';
import type { Buyer, DemandMetrics, DemandReport, Role } from '../types';

const fetchMock = vi.fn<typeof fetch>();
function json(body: unknown) { return new Response(JSON.stringify(body), { status: 200 }); }
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); setCsrfToken('test-token'); });

function renderAt(children: ReactNode, path = '/', role: Role = 'admin') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AuthContext.Provider value={{ session: { id: 'u', email: 'test@example.test', role, csrf_token: 'test-token' }, loading: false, error: null, refresh: vi.fn(), login: vi.fn(), logout: vi.fn() }}>
          {children}
        </AuthContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const metrics = (score: number | null, level: DemandMetrics['level'], relevant: number): DemandMetrics => ({
  score, level, confidence: 'low', searches: 2, searches_failed: 0, searches_pending: 0, search_results: 20,
  candidates: 6, pages_checked: 5, relevant_companies: relevant, demand_signals: 3, buyers: relevant,
  buyers_with_email: relevant, buyers_with_phone: 1,
});

const report: DemandReport = {
  product_id: 'p-1', product_name: 'Test marble tiles', category: 'Tiles', generated_at: '', runs: 1,
  method: 'Demand score explanation. Not a market-size forecast.',
  summary: metrics(62, 'High', 4),
  top_market: { country: 'US', label: 'United States', ...metrics(71, 'High', 3) },
  top_industry: { industry: 'importer distributor', label: 'Importer Distributor', ...metrics(62, 'High', 4) },
  by_country: [
    { country: 'US', label: 'United States', ...metrics(71, 'High', 3) },
    { country: 'DE', label: 'Germany', ...metrics(20, 'Low', 1) },
  ],
  by_industry: [{ industry: 'importer distributor', label: 'Importer Distributor', ...metrics(62, 'High', 4) }],
  matrix: [
    { country: 'US', industry: 'importer distributor', ...metrics(71, 'High', 3) },
    { country: 'DE', industry: 'importer distributor', ...metrics(20, 'Low', 1) },
  ],
  signal_examples: [{ country: 'US', industry: 'importer distributor', signal: 'importer', title: 'Test Importer Co', snippet: 'Importer of marble tiles', url: 'https://importer.example.test', buyer_id: 'b-1' }],
};

describe('market demand', () => {
  it('ranks markets and industries for the selected product and links to buyers', async () => {
    fetchMock.mockImplementation(async (url) => {
      if (String(url).endsWith('/demand')) return json([{ product_id: 'p-1', product_name: 'Test marble tiles', category: 'Tiles', status: 'active', runs: 1, top_market: 'United States', top_industry: 'Importer Distributor', ...metrics(62, 'High', 4) }]);
      if (String(url).endsWith('/demand/p-1')) return json(report);
      return json([]);
    });
    renderAt(<DemandPage />);
    const marketTable = await screen.findByRole('region', { name: 'Demand by market' });
    const rows = within(marketTable).getAllByRole('row');
    expect(rows[1]).toHaveTextContent('United States');
    expect(rows[2]).toHaveTextContent('Germany');
    expect(within(marketTable).getByRole('link', { name: /View 3 buyers/ })).toHaveAttribute('href', '/buyers?product_id=p-1&country=US');
    const industryTable = screen.getByRole('region', { name: 'Demand by industry' });
    expect(within(industryTable).getByText('Importers & distributors')).toBeInTheDocument();
    expect(within(industryTable).getByRole('link', { name: /View 4 buyers/ })).toHaveAttribute('href', '/buyers?product_id=p-1&category=Importer+Distributor');
    expect(screen.getByRole('region', { name: 'Demand by market and industry' })).toBeInTheDocument();
    expect(screen.getByText('Test Importer Co')).toBeInTheDocument();
  });

  it('offers a scan when a product has no demand data', async () => {
    fetchMock.mockImplementation(async (url) => {
      if (String(url).endsWith('/demand')) return json([{ product_id: 'p-2', product_name: 'New product', category: '', status: 'active', runs: 0, top_market: null, top_industry: null, ...metrics(null, 'Not scanned', 0) }]);
      return json({ ...report, product_id: 'p-2', product_name: 'New product', runs: 0 });
    });
    renderAt(<DemandPage />);
    expect(await screen.findByRole('link', { name: /Scan markets for demand/ })).toHaveAttribute('href', '/discovery?product_id=p-2');
  });
});

const buyer = (id: string, name: string, email: string | null): Buyer => ({
  id, name, country: 'US', website: null, domain: `${id}.example.test`, description: '', buyer_category: 'Importer Distributor',
  activity_status: 'Unknown', priority: 'C', quality_score: 40, verification_state: 'NOT_VERIFIED', contacts_count: email ? 1 : 0,
  primary_email: email, primary_phone: email ? '+1 415 555 0100' : null, created_at: '', updated_at: '',
});

describe('buyer identification and bulk email', () => {
  it('shows contact details, filters by URL, and emails selected buyers', async () => {
    const buyers = [buyer('b-1', 'Alpha Test Imports', 'pat@alpha.example.test'), buyer('b-2', 'Beta Test Traders', null)];
    fetchMock.mockImplementation(async (url, options) => {
      const path = String(url);
      if (options?.method === 'POST') return json({ sent: 1, failed: 0, skipped: 1, results: [
        { buyer_id: 'b-1', buyer_name: 'Alpha Test Imports', recipient_email: 'pat@alpha.example.test', status: 'sent', message: 'Email sent successfully.' },
        { buyer_id: 'b-2', buyer_name: 'Beta Test Traders', recipient_email: null, status: 'skipped', message: 'No email address on file for this company.' },
      ] });
      if (path.startsWith('/api/v1/buyers?')) return json(buyers);
      if (path.endsWith('/buyers/categories')) return json(['Importer Distributor']);
      if (path.endsWith('/emails/config')) return json({ configured: true, smtp_from_name: 'Test Sender', smtp_from_email: 'sender@example.test' });
      if (path.includes('/emails/bulk-template')) return json({ subject: 'Supply of {{product}} for {{company}}', body: 'Dear {{greeting_name}},\n\nHello.', product_id: null, placeholders: [] });
      return json([]);
    });
    const user = userEvent.setup();
    renderAt(<BuyersPage />, '/buyers?country=US&category=Importer%20Distributor');
    expect(await screen.findByRole('link', { name: 'pat@alpha.example.test' })).toHaveAttribute('href', 'mailto:pat@alpha.example.test');
    expect(screen.getByRole('link', { name: '+1 415 555 0100' })).toHaveAttribute('href', 'tel:+14155550100');
    const listCall = fetchMock.mock.calls.map(([u]) => String(u)).find((u) => u.startsWith('/api/v1/buyers?'));
    expect(listCall).toContain('country=US');
    expect(listCall).toContain('category=Importer+Distributor');

    await user.click(screen.getByRole('checkbox', { name: 'Select Alpha Test Imports' }));
    await user.click(screen.getByRole('checkbox', { name: 'Select Beta Test Traders' }));
    await user.click(screen.getByRole('button', { name: /Email selected \(2\)/ }));
    expect(await screen.findByDisplayValue('Supply of {{product}} for {{company}}')).toBeInTheDocument();
    expect(screen.getByText(/1 of 2 selected companies have an email address/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Send to 1 company' }));

    await waitFor(() => expect(screen.getByText('1 sent · 0 failed · 1 skipped')).toBeInTheDocument());
    const post = fetchMock.mock.calls.find(([, o]) => o?.method === 'POST');
    expect(post?.[0]).toBe('/api/v1/emails/bulk');
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({ buyer_ids: ['b-1', 'b-2'], skip_recent_days: 7, product_id: null });
  });

  it('hides selection and bulk email from read-only roles', async () => {
    fetchMock.mockImplementation(async (url) => json(String(url).startsWith('/api/v1/buyers?') ? [buyer('b-1', 'Alpha Test Imports', 'pat@alpha.example.test')] : []));
    renderAt(<BuyersPage />, '/buyers', 'viewer');
    expect(await screen.findByText('Alpha Test Imports')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Email selected/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
  });
});
