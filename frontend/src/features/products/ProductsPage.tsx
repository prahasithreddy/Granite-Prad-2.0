import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowRight, Package, Pencil, Plus } from 'lucide-react';
import { Badge, EmptyState, Modal, PageHeading, Remote, StatusBadge } from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import type { Dashboard, Product } from '../../types';
import { canEdit, useAuth } from '../auth/context';
import { ProductForm } from './ProductForm';

export function ProductsPage() {
  const { session } = useAuth();
  const editable = canEdit(session?.role);
  const [editing, setEditing] = useState<Product | 'new' | null>(null);
  const query = useQuery({ queryKey: ['products'], queryFn: ({ signal }) => api<Product[]>('/products', { signal }) });
  const dashboardQuery = useQuery({ queryKey: ['dashboard'], queryFn: ({ signal }) => api<Dashboard>('/dashboard', { signal }) });

  const statsMap = new Map((dashboardQuery.data?.products_breakdown || []).map((b) => [b.product_id, b]));

  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / PRODUCTS"
        title="A catalogue with clarity."
        description="Define what you offer. Give buyer assessments a reliable product reference."
        action={editable && <button className="button primary" type="button" onClick={() => setEditing('new')}><Plus size={17} />Create product</button>}
      />
      <div className="notice subtle">
        <Package size={19} aria-hidden="true" />
        <p>No brochure claims are preloaded. Add only product information you can support.</p>
      </div>
      <Remote query={query}>
        {(products) => products.length ? (
          <div className="product-grid">
            {products.map((product) => {
              const stats = statsMap.get(product.id);
              return (
                <article className="panel product-card" key={product.id}>
                  <div className="product-card-header">
                    <span className="product-icon"><Package size={24} aria-hidden="true" /></span>
                    <StatusBadge value={product.status} />
                  </div>
                  <p className="eyebrow">{product.category || 'Category not set'}</p>
                  <h2>{product.name}</h2>
                  <p className="muted preserve-lines">{product.description || 'No description recorded.'}</p>
                  <dl className="product-specs">
                    <div><dt>Variety</dt><dd>{product.variety || 'Not set'}</dd></div>
                    <div><dt>Finish</dt><dd>{product.finish || 'Not set'}</dd></div>
                    <div><dt>Target countries</dt><dd>{product.target_countries.length ? product.target_countries.join(', ') : 'None configured'}</dd></div>
                  </dl>
                  <div className="keyword-list" aria-label="Search keywords">
                    {product.search_keywords.length ? product.search_keywords.map((keyword, index) => (
                      <Badge key={`${keyword}-${index}`}>{keyword}</Badge>
                    )) : <span className="muted small">No search keywords</span>}
                  </div>
                  {stats && (
                    <div style={{ margin: '14px 0 6px', padding: '10px 14px', borderRadius: '7px', background: '#f8faf7', border: '1px solid #e5eae2', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                      <div style={{ display: 'flex', gap: '14px' }}>
                        <div>
                          <span style={{ fontSize: '1.05rem', fontWeight: 700, display: 'block', color: 'var(--ink)' }}>{stats.buyers_count}</span>
                          <span className="small muted" style={{ fontSize: '0.68rem' }}>Buyers</span>
                        </div>
                        <div style={{ borderLeft: '1px solid #d9e0d6', paddingLeft: '14px' }}>
                          <span style={{ fontSize: '1.05rem', fontWeight: 700, display: 'block', color: '#2a6758' }}>{stats.contacts_count}</span>
                          <span className="small muted" style={{ fontSize: '0.68rem' }}>Contacts</span>
                        </div>
                      </div>
                      {stats.buyers_count > 0 ? (
                        <Link to={`/buyers?product_id=${encodeURIComponent(product.id)}`} className="text-link" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
                          Explore buyers <ArrowRight size={13} />
                        </Link>
                      ) : (
                        <Link to="/discovery" className="text-link" style={{ fontSize: '0.78rem' }}>
                          Find buyers <ArrowRight size={13} />
                        </Link>
                      )}
                    </div>
                  )}
                  <footer>
                    <span className="small muted">Updated {dateTime(product.updated_at)}</span>
                    {editable && (
                      <button className="text-button" type="button" aria-label={`Edit ${product.name}`} onClick={() => setEditing(product)}>
                        <Pencil size={14} />Edit
                      </button>
                    )}
                  </footer>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="panel">
            <EmptyState title="Your catalogue is ready to take shape">
              Create your first product to give buyer matching a reference. Nothing has been assumed or populated for you.
            </EmptyState>
          </div>
        )}
      </Remote>
      {editing && editable && (
        <Modal title={editing === 'new' ? 'Create a product' : 'Edit product'} onClose={() => setEditing(null)}>
          <ProductForm product={editing === 'new' ? undefined : editing} onClose={() => setEditing(null)} />
        </Modal>
      )}
    </>
  );
}