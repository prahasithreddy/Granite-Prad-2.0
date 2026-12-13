import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { ErrorNotice, Field, SubmitButton } from '../../components/ui';
import { TOP_GRANITE_MARKETS, OTHER_COUNTRIES } from '../../lib/countries';
import { useAction } from '../../lib/query';
import type { BuyerDetail, BuyerInput, Country } from '../../types';

export function BuyerForm({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [country, setCountry] = useState<Country>('IN');
  const mutation = useAction<BuyerInput, BuyerDetail>('/buyers', 'POST', (buyer) => {
    onClose();
    void navigate(`/buyers/${encodeURIComponent(buyer.id)}`);
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? '').trim();
    mutation.mutate({
      name: text('name'),
      country,
      website: text('website') || null,
      description: text('description'),
      buyer_category: text('buyer_category') || 'Unknown',
      source_url: text('source_url'),
      source_excerpt: text('source_excerpt'),
    });
  }

  return (
    <form className="form-stack" onSubmit={submit}>
      <p className="muted">Enter what you found, in your own words. We'll review and prioritize it automatically.</p>
      <ErrorNotice error={mutation.error} />
      <div className="form-grid">
        <Field label="Company name">
          <input name="name" required maxLength={300} />
        </Field>
        <Field label="Country">
          <select value={country} onChange={(event) => setCountry(event.target.value)}>
            <optgroup label="Top Granite Markets">
              {TOP_GRANITE_MARKETS.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name} ({item.code})
                </option>
              ))}
            </optgroup>
            <optgroup label="All Global Countries">
              {OTHER_COUNTRIES.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name} ({item.code})
                </option>
              ))}
            </optgroup>
          </select>
        </Field>
        <Field label="Website (optional)">
          <input name="website" type="url" placeholder="https://" pattern="https?://.+" />
        </Field>
        <Field label="Buyer category" hint="Leave blank if not supported by evidence.">
          <input name="buyer_category" placeholder="Unknown" />
        </Field>
      </div>
      <Field label="Description">
        <textarea name="description" rows={3} />
      </Field>
      <div className="form-section-label">Source evidence · required</div>
      <Field label="Source URL">
        <input name="source_url" type="url" required pattern="https?://.+" placeholder="https://" />
      </Field>
      <Field label="Source excerpt" hint="Paste the exact text you found — not a guess or summary.">
        <textarea name="source_excerpt" rows={4} required />
      </Field>
      <div className="form-actions">
        <button className="button secondary" type="button" onClick={onClose}>
          Cancel
        </button>
        <SubmitButton pending={mutation.isPending}>Add buyer</SubmitButton>
      </div>
    </form>
  );
}