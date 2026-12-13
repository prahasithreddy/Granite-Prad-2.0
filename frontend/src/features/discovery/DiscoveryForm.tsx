import { useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Info, LoaderCircle } from 'lucide-react';
import { Badge, EmptyState, ErrorNotice, Field } from '../../components/ui';
import { TOP_GRANITE_MARKETS, OTHER_COUNTRIES, COUNTRIES_DICT } from '../../lib/countries';
import { countries } from '../../lib/format';
import { DEFAULT_INDUSTRY_TERMS, INDUSTRY_PRESETS, industryLabel } from '../../lib/industries';
import { useAction } from '../../lib/query';
import type { Country, DiscoveryRunInput, Product, RunDetail } from '../../types';

const TOP_MARKET_CODES: Country[] = TOP_GRANITE_MARKETS.map((item) => item.code);
const MAX_SEARCHES = 60;
const MAX_INDUSTRIES = 8;
const ACKNOWLEDGMENT = 'I understand these are public business contacts found online, not verified buyers. I will check their accuracy before contacting them.';

export function DiscoveryForm({ products, providerEnabled, onCreated }: {
  products: Product[];
  providerEnabled: boolean;
  onCreated: (run: RunDetail) => void;
}) {
  const [searchParams] = useSearchParams();
  const requestedProduct = searchParams.get('product_id') ?? '';
  const [productId, setProductId] = useState(() => products.some((item) => item.id === requestedProduct) ? requestedProduct : '');
  const [selectedCountries, setSelectedCountries] = useState<Country[]>(() => {
    const initial = products.find((item) => item.id === requestedProduct);
    return initial?.target_countries.length ? initial.target_countries.filter((c) => Boolean(COUNTRIES_DICT[c])) : TOP_MARKET_CODES;
  });
  const [industries, setIndustries] = useState<string[]>(DEFAULT_INDUSTRY_TERMS);
  const [customIndustry, setCustomIndustry] = useState('');
  const [customMarkets, setCustomMarkets] = useState<Country[]>([]);
  const [maximum, setMaximum] = useState('5');
  const [acknowledged, setAcknowledged] = useState(false);
  const [created, setCreated] = useState(false);
  const [validation, setValidation] = useState<string | null>(null);
  const product = products.find((item) => item.id === productId);

  // Available markets include all top granite markets, any custom added countries, and any product target countries
  const availableMarkets: Country[] = Array.from(new Set([
    ...TOP_MARKET_CODES,
    ...(product?.target_countries || []).filter((c) => Boolean(COUNTRIES_DICT[c])),
    ...customMarkets,
  ]));

  // Recheck against the latest catalogue even if it changed after selection.
  const allowedCountries = availableMarkets.filter(
    (country) => !product || !product.target_countries.length || product.target_countries.includes(country)
  );
  const effectiveCountries = availableMarkets.filter(
    (country) => selectedCountries.includes(country) && allowedCountries.includes(country)
  );
  const hasKeywords = product?.search_keywords.some((keyword) => keyword.trim());
  const searchCount = effectiveCountries.length * industries.length;

  function toggleIndustry(term: string, checked: boolean) {
    setIndustries((current) => checked ? [...current, term].slice(0, MAX_INDUSTRIES) : current.filter((value) => value !== term));
  }

  function addCustomIndustry() {
    const term = customIndustry.trim().replace(/\s+/g, ' ').toLowerCase();
    if (term.length < 2 || term.length > 80) return;
    if (!industries.includes(term) && industries.length < MAX_INDUSTRIES) setIndustries((current) => [...current, term]);
    setCustomIndustry('');
  }
  const mutation = useAction<DiscoveryRunInput, RunDetail>('/discovery/runs', 'POST', (run) => {
    setAcknowledged(false);
    setCreated(true);
    onCreated(run);
  });

  function changeProduct(id: string) {
    setProductId(id);
    const nextProduct = products.find((item) => item.id === id);
    if (!nextProduct || !nextProduct.target_countries.length) {
      setSelectedCountries((current) => current.length ? current : TOP_MARKET_CODES);
    } else {
      setSelectedCountries(nextProduct.target_countries.filter((c) => Boolean(COUNTRIES_DICT[c])));
    }
    setCreated(false);
    setValidation(null);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setCreated(false);
    const limit = Number(maximum);
    if (!product || !hasKeywords || !effectiveCountries.length) {
      setValidation('Choose an active product with search keywords and at least one allowed target market.');
      return;
    }
    if (!Number.isInteger(limit) || limit < 1 || limit > 25) {
      setValidation('Maximum companies per country must be a whole number from 1 to 25.');
      return;
    }
    if (!industries.length) {
      setValidation('Choose at least one industry or buyer type to search.');
      return;
    }
    if (searchCount > MAX_SEARCHES) {
      setValidation(`That is ${searchCount} searches (markets × industries). Keep it to ${MAX_SEARCHES} or fewer per run.`);
      return;
    }
    if (!acknowledged || !providerEnabled || mutation.isPending) return;
    setValidation(null);
    mutation.mutate({
      product_id: product.id,
      countries: effectiveCountries,
      max_candidates_per_country: limit,
      industries,
      policy_acknowledged: true,
    });
  }

  if (!products.length) {
    return (
      <EmptyState title="An active product is needed" action={<Link className="text-link" to="/products">Go to Products</Link>}>
        In Products, create or activate a product with relevant search keywords and, optionally, target countries. Any product and any country can be searched; an empty or draft-only catalogue cannot start discovery.
      </EmptyState>
    );
  }

  return (
    <form className="panel-content form-stack" onSubmit={submit}>
      <ErrorNotice error={mutation.error} />
      <ErrorNotice error={validation ? new Error(validation) : null} />
      {created && <p className="notice success" role="status">Started! Follow progress in the list below — this can take a few minutes.</p>}
      <div className="discovery-fields">
        <Field label="Product">
          <select required value={productId} onChange={(event) => changeProduct(event.target.value)}>
            <option value="">Select an active product</option>
            {products.map((item) => <option key={item.id} value={item.id}>{item.name}{item.category ? ` · ${item.category}` : ''}</option>)}
          </select>
        </Field>
        <Field label="How many companies to look for, per country">
          <input type="number" min={1} max={25} step={1} required value={maximum} onChange={(event) => setMaximum(event.target.value)} />
        </Field>
      </div>
      <p className="small muted">Choose 1–25. We'll try to find that many, but we may find fewer.</p>
      {product && (
        <div className="discovery-keywords">
          <h3>Search keywords</h3>
          <div className="discovery-tags">
            {product.search_keywords.map((keyword, index) => <Badge key={`${index}-${keyword}`}>{keyword}</Badge>)}
          </div>
          {!hasKeywords && <p className="notice">This product needs relevant search keywords before discovery.</p>}
          <Link className="text-link small" to="/products">Manage product/category and keywords in Products</Link>
        </div>
      )}
      <fieldset className="discovery-markets" aria-describedby="market-help">
        <legend>Target markets</legend>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', flexWrap: 'wrap', gap: '8px' }}>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="button secondary small-button"
              onClick={() => setSelectedCountries(allowedCountries)}
            >
              Select all available
            </button>
            <button
              type="button"
              className="button secondary small-button"
              onClick={() => setSelectedCountries([])}
            >
              Clear all
            </button>
            <span className="small muted" style={{ marginLeft: '4px' }}>
              {effectiveCountries.length} of {allowedCountries.length} markets selected
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <select
              aria-label="Add another country to target markets"
              className="small-input"
              value=""
              style={{ fontSize: '0.85rem', padding: '5px 8px' }}
              onChange={(e) => {
                const code = e.target.value;
                if (code) {
                  if (!customMarkets.includes(code)) {
                    setCustomMarkets((prev) => [...prev, code]);
                  }
                  if (!selectedCountries.includes(code)) {
                    setSelectedCountries((prev) => [...prev, code]);
                  }
                }
              }}
            >
              <option value="">+ Add any other country…</option>
              {OTHER_COUNTRIES.filter((c) => !availableMarkets.includes(c.code)).map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name} ({c.code})
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="discovery-market-options">
          {availableMarkets.map((country) => {
            const allowed = allowedCountries.includes(country);
            return (
              <label className="discovery-market checkbox-label" key={country}>
                <input
                  type="checkbox"
                  checked={effectiveCountries.includes(country)}
                  disabled={!allowed}
                  onChange={(event) => setSelectedCountries((current) => event.target.checked ? [...current, country] : current.filter((value) => value !== country))}
                />
                <span>{countries[country] || country}{!allowed && <span className="small muted"> · Not in product target countries</span>}</span>
              </label>
            );
          })}
        </div>
        <p id="market-help" className="small muted">This is where we'll search, not a confirmed location for every company we find. Only markets set up for this product are available here.</p>
        {!effectiveCountries.length && <p className="notice">Select at least one available market. If none are available, update the product’s target countries in Products.</p>}
      </fieldset>
      <fieldset className="discovery-markets" aria-describedby="industry-help">
        <legend>Industries / buyer types</legend>
        <div className="discovery-market-options">
          {Array.from(new Set([...INDUSTRY_PRESETS.map((item) => item.term), ...industries])).map((term) => (
            <label className="discovery-market checkbox-label" key={term}>
              <input
                type="checkbox"
                checked={industries.includes(term)}
                disabled={!industries.includes(term) && industries.length >= MAX_INDUSTRIES}
                onChange={(event) => toggleIndustry(term, event.target.checked)}
              />
              <span>{industryLabel(term)}</span>
            </label>
          ))}
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap', marginTop: '12px' }}>
          <input
            aria-label="Add another industry or buyer type"
            className="small-input"
            style={{ fontSize: '0.85rem', padding: '6px 10px', minWidth: '240px' }}
            placeholder="Add another, e.g. hospital procurement"
            maxLength={80}
            value={customIndustry}
            onChange={(event) => setCustomIndustry(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); addCustomIndustry(); } }}
          />
          <button type="button" className="button secondary small-button" onClick={addCustomIndustry} disabled={industries.length >= MAX_INDUSTRIES}>Add industry</button>
        </div>
        <p id="industry-help" className="small muted">
          Each market is searched once per industry: {effectiveCountries.length} market{effectiveCountries.length === 1 ? '' : 's'} × {industries.length} industr{industries.length === 1 ? 'y' : 'ies'} = {searchCount} search{searchCount === 1 ? '' : 'es'} (max {MAX_SEARCHES}). Results feed the Market Demand report.
        </p>
        {searchCount > MAX_SEARCHES && <p className="notice">Too many searches for one run. Remove some markets or industries.</p>}
      </fieldset>
      <div className="permission-box">
        <Info size={18} aria-hidden="true" />
        <div>
          <strong>Before you start</strong>
          <p>We only look at public websites, and we never bypass a website's rules to get information. Please review what we find before contacting anyone.</p>
          <label className="checkbox-label">
            <input type="checkbox" required checked={acknowledged} onChange={(event) => setAcknowledged(event.target.checked)} />
            <span>{ACKNOWLEDGMENT}</span>
          </label>
        </div>
      </div>
      <div className="form-actions">
        <button className="button primary" type="submit" disabled={mutation.isPending || !providerEnabled || !product || !hasKeywords || !effectiveCountries.length || !industries.length || searchCount > MAX_SEARCHES}>
          {mutation.isPending && <LoaderCircle className="spin" size={16} aria-hidden="true" />}
          {mutation.isPending ? 'Searching…' : 'Find companies'}
        </button>
      </div>
    </form>
  );
}