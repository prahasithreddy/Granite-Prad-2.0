import type { FormEvent } from 'react';
import { ErrorNotice, Field, SubmitButton } from '../../components/ui';
import { commaList } from '../../lib/format';
import { useAction } from '../../lib/query';
import type { Product, ProductInput } from '../../types';

export function ProductForm({ product, onClose }: { product?: Product; onClose: () => void }) {
  const mutation = useAction<ProductInput, Product>(
    product ? `/products/${encodeURIComponent(product.id)}` : '/products',
    product ? 'PATCH' : 'POST',
    onClose
  );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? '').trim();
    mutation.mutate({
      name: text('name'),
      category: text('category'),
      description: text('description'),
      variety: text('variety'),
      finish: text('finish'),
      target_countries: commaList(text('target_countries')).map((c) => c.toUpperCase()),
      search_keywords: commaList(text('search_keywords')),
      status: text('status') as ProductInput['status'],
    });
  }

  return (
    <form className="form-stack" onSubmit={submit}>
      <p className="muted">
        Use your approved product information. Categories, varieties, and finishes are configurable—not preset claims.
      </p>
      <ErrorNotice error={mutation.error} />
      <div className="form-grid">
        <Field label="Product name">
          <input name="name" defaultValue={product?.name} required />
        </Field>
        <Field label="Category">
          <input name="category" defaultValue={product?.category} />
        </Field>
        <Field label="Variety">
          <input name="variety" defaultValue={product?.variety} />
        </Field>
        <Field label="Finish">
          <input name="finish" defaultValue={product?.finish} />
        </Field>
      </div>
      <Field label="Description">
        <textarea name="description" rows={4} defaultValue={product?.description} />
      </Field>
      <Field
        label="Target countries"
        hint="Comma-separated 2-letter country codes (e.g. IN, GB, US, AE, AU, CA, SA, DE). Supports any global country."
      >
        <input
          name="target_countries"
          defaultValue={(product?.target_countries ?? ['IN', 'GB']).join(', ')}
        />
      </Field>
      <Field label="Search keywords" hint="Comma-separated terms. Only enter relevant, supported descriptors.">
        <input name="search_keywords" defaultValue={product?.search_keywords.join(', ')} />
      </Field>
      <Field label="Status">
        <select name="status" defaultValue={product?.status ?? 'draft'}>
          <option value="draft">Draft</option>
          <option value="active">Active</option>
          <option value="archived">Archived</option>
        </select>
      </Field>
      <div className="form-actions">
        <button className="button secondary" type="button" onClick={onClose}>
          Cancel
        </button>
        <SubmitButton pending={mutation.isPending}>
          {product ? 'Save changes' : 'Create product'}
        </SubmitButton>
      </div>
    </form>
  );
}