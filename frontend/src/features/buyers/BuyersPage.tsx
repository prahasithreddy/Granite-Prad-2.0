import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowUpRight, Mail, Phone, Plus, Search, Send } from 'lucide-react';
import { EmptyState, Field, FitBadge, Modal, PageHeading, Panel, Remote } from '../../components/ui';
import { api } from '../../lib/api';
import { TOP_GRANITE_MARKETS, OTHER_COUNTRIES } from '../../lib/countries';
import { countries } from '../../lib/format';
import type { Buyer, Product } from '../../types';
import { canEdit, useAuth } from '../auth/context';
import { BulkEmailComposer } from './BulkEmailComposer';
import { BuyerForm } from './BuyerForm';

const MAX_BULK = 25;

export function BuyersPage() {
  const { session } = useAuth();
  const editor = canEdit(session?.role);
  const [searchParams, setSearchParams] = useSearchParams();
  const [q, setQ] = useState('');
  const [search, setSearch] = useState('');
  const [priority, setPriority] = useState('');
  const [adding, setAdding] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [composing, setComposing] = useState(false);

  // URL-backed filters so Market Demand and Overview can link to a filtered list.
  const productId = searchParams.get('product_id') || '';
  const country = searchParams.get('country') || '';
  const category = searchParams.get('category') || '';
  function setParam(key: string, value: string) {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(key, value);
      else next.delete(key);
      return next;
    });
  }

  useEffect(() => { const timer = setTimeout(() => setSearch(q.trim()), 300); return () => clearTimeout(timer); }, [q]);

  const productsQuery = useQuery({ queryKey: ['products'], queryFn: ({ signal }) => api<Product[]>('/products', { signal }) });
  const categoriesQuery = useQuery({ queryKey: ['buyer-categories'], queryFn: ({ signal }) => api<string[]>('/buyers/categories', { signal }) });

  const query = useQuery({
    queryKey: ['buyers', search, country, priority, productId, category],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ q: search, country, priority });
      if (productId) params.set('product_id', productId);
      if (category) params.set('category', category);
      return api<Buyer[]>(`/buyers?${params.toString()}`, { signal });
    },
  });

  const filtered = Boolean(search || country || priority || productId || category);
  const visibleIds = new Set(query.data?.map((buyer) => buyer.id) ?? []);
  const selectedVisible = selected.filter((id) => visibleIds.has(id));
  const selectedBuyers = (query.data ?? []).filter((buyer) => selectedVisible.includes(buyer.id));

  function toggle(id: string, checked: boolean) {
    setSelected((current) => checked ? [...current, id].slice(0, MAX_BULK) : current.filter((value) => value !== id));
  }

  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / BUYERS"
        title="Know who you’re reaching."
        description="Companies found for your products, with their published email addresses and phone numbers. Select several to email them together."
        action={editor && <button className="button primary" type="button" onClick={() => setAdding(true)}><Plus size={17} />Add buyer</button>}
      />
      <Panel
        title="Buyer directory"
        description="Up to 200 results per search. Narrow the filters to find a specific record."
        action={editor && (
          <button className="button primary small-button" type="button" disabled={!selectedVisible.length} onClick={() => setComposing(true)}>
            <Send size={15} aria-hidden="true" />
            Email selected{selectedVisible.length ? ` (${selectedVisible.length})` : ''}
          </button>
        )}
      >
        <div className="filters" style={{ gridTemplateColumns: 'minmax(180px, 1.2fr) minmax(160px, 1fr) minmax(160px, 1fr) 150px 140px' }}>
          <Field label="Search buyers">
            <span className="search-input">
              <Search size={17} aria-hidden="true" />
              <input type="search" value={q} onChange={(event) => setQ(event.target.value)} placeholder="Search name or keyword" />
            </span>
          </Field>
          <Field label="Product">
            <select aria-label="Product" value={productId} onChange={(event) => setParam('product_id', event.target.value)}>
              <option value="">All products</option>
              {productsQuery.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Field>
          <Field label="Industry">
            <select aria-label="Industry" value={category} onChange={(event) => setParam('category', event.target.value)}>
              <option value="">All industries</option>
              {category && !categoriesQuery.data?.includes(category) && <option value={category}>{category}</option>}
              {categoriesQuery.data?.map((item) => <option key={item} value={item}>{item}</option>)}
            </select>
          </Field>
          <Field label="Country">
            <select value={country} onChange={(event) => setParam('country', event.target.value)}>
              <option value="">All countries</option>
              <optgroup label="Top Markets">
                {TOP_GRANITE_MARKETS.map((item) => <option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}
              </optgroup>
              <optgroup label="All Global Countries">
                {OTHER_COUNTRIES.map((item) => <option key={item.code} value={item.code}>{item.name} ({item.code})</option>)}
              </optgroup>
            </select>
          </Field>
          <Field label="Match quality">
            <select value={priority} onChange={(event) => setPriority(event.target.value)}>
              <option value="">Any match quality</option>
              <option value="A">Strong match</option>
              <option value="B">Good match</option>
              <option value="C">Possible match</option>
              <option value="D">Needs more info</option>
            </select>
          </Field>
        </div>
        <Remote query={query}>
          {(buyers) => (
            <>
              {buyers.length ? (
                <>
                  <div className="table-scroll" role="region" aria-label="Buyer directory" tabIndex={0}>
                    <table>
                      <caption className="sr-only">Buyer search results, limited to 200</caption>
                      <thead>
                        <tr>
                          {editor && (
                            <th scope="col" style={{ width: '44px', padding: '12px 8px 12px 18px' }}>
                              <input
                                type="checkbox"
                                aria-label="Select all buyers with an email address"
                                checked={selectedVisible.length > 0 && selectedVisible.length === Math.min(MAX_BULK, buyers.filter((b) => b.primary_email).length)}
                                onChange={(event) => setSelected(event.target.checked ? buyers.filter((b) => b.primary_email).map((b) => b.id).slice(0, MAX_BULK) : [])}
                              />
                            </th>
                          )}
                          <th scope="col" style={{ width: '60px', textAlign: 'center', padding: '12px 14px' }}>Sr. No.</th>
                          <th scope="col">Company</th>
                          <th scope="col">Country</th>
                          <th scope="col">Industry</th>
                          <th scope="col">Email &amp; phone</th>
                          <th scope="col">Match</th>
                        </tr>
                      </thead>
                      <tbody>
                        {buyers.map((buyer, index) => (
                          <tr key={buyer.id}>
                            {editor && (
                              <td style={{ padding: '18px 8px 18px 18px' }}>
                                <input
                                  type="checkbox"
                                  aria-label={`Select ${buyer.name}`}
                                  checked={selectedVisible.includes(buyer.id)}
                                  disabled={!selectedVisible.includes(buyer.id) && selectedVisible.length >= MAX_BULK}
                                  onChange={(event) => toggle(buyer.id, event.target.checked)}
                                />
                              </td>
                            )}
                            <td style={{ textAlign: 'center', color: 'var(--muted)', fontWeight: 600, fontSize: '0.78rem', padding: '18px 14px' }}>{index + 1}</td>
                            <td>
                              <Link className="buyer-name" to={`/buyers/${encodeURIComponent(buyer.id)}`}>
                                {buyer.name}
                                <ArrowUpRight size={14} />
                              </Link>
                              <p className="small muted">{buyer.domain || 'Website not recorded'}</p>
                              {buyer.matched_products && buyer.matched_products.length > 0 && (
                                <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap', marginTop: '5px' }}>
                                  {buyer.matched_products.map((prod) => (
                                    <span key={prod} className="badge" style={{ fontSize: '0.66rem', background: '#f1f5f9', color: '#475569' }}>{prod}</span>
                                  ))}
                                </div>
                              )}
                            </td>
                            <td>{countries[buyer.country] || buyer.country}</td>
                            <td>{buyer.buyer_category}</td>
                            <td>
                              <div className="cell-stack">
                                {buyer.primary_email && (
                                  <a className="text-link break-word" href={`mailto:${buyer.primary_email}`}><Mail size={12} aria-hidden="true" />{buyer.primary_email}</a>
                                )}
                                {buyer.primary_phone && (
                                  <a className="text-link" href={`tel:${buyer.primary_phone.replace(/[^\d+]/g, '')}`}><Phone size={12} aria-hidden="true" />{buyer.primary_phone}</a>
                                )}
                                {buyer.contacts_count && buyer.contacts_count > 0 ? (
                                  <span className="small muted">{buyer.contacts_count} {buyer.contacts_count === 1 ? 'contact' : 'contacts'} on record</span>
                                ) : (
                                  <span className="small muted">None recorded</span>
                                )}
                              </div>
                            </td>
                            <td><FitBadge priority={buyer.priority} /></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <p className="panel-note">
                    Showing {buyers.length} {buyers.length === 1 ? 'record' : 'records'} · Maximum 200 results{buyers.length === 200 ? ' · Limit reached; refine your search.' : ''}
                    {editor && ` · Select up to ${MAX_BULK} companies to email at once.`}
                  </p>
                </>
              ) : (
                <EmptyState
                  title={filtered ? 'No buyers match these filters' : 'A clean slate for better intelligence'}
                  action={
                    filtered ? (
                      <button
                        className="button secondary"
                        onClick={() => { setQ(''); setSearch(''); setPriority(''); setSearchParams(new URLSearchParams()); }}
                      >
                        Clear filters
                      </button>
                    ) : undefined
                  }
                >
                  {filtered
                    ? 'Try another keyword, country, product, industry or match quality.'
                    : 'Add a buyer with source evidence, or choose an active product, markets and industries in Discovery for automatic company search and contact collection.'}
                </EmptyState>
              )}
            </>
          )}
        </Remote>
      </Panel>
      {adding && <Modal title="Add a buyer" onClose={() => setAdding(false)}><BuyerForm onClose={() => setAdding(false)} /></Modal>}
      {composing && (
        <Modal title={`Email ${selectedBuyers.length} ${selectedBuyers.length === 1 ? 'company' : 'companies'}`} onClose={() => setComposing(false)}>
          <BulkEmailComposer
            buyers={selectedBuyers}
            products={productsQuery.data ?? []}
            initialProductId={productId}
            onDone={() => setSelected([])}
            onClose={() => setComposing(false)}
          />
        </Modal>
      )}
    </>
  );
}
