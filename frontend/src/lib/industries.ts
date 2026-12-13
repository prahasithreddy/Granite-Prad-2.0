// Buyer / industry segments offered when searching for demand. The value is what is
// searched for alongside the product and country; users can also type their own.
export interface IndustryPreset { label: string; term: string }

export const INDUSTRY_PRESETS: IndustryPreset[] = [
  { label: 'Importers & distributors', term: 'importer distributor' },
  { label: 'Wholesalers & traders', term: 'wholesaler trader' },
  { label: 'Retailers & showrooms', term: 'retailer showroom' },
  { label: 'Manufacturers & processors', term: 'manufacturer processor' },
  { label: 'Fabricators & installers', term: 'fabricator installer' },
  { label: 'Construction & contractors', term: 'construction contractor' },
  { label: 'Architects & interior designers', term: 'architect interior designer' },
  { label: 'Real estate developers', term: 'real estate developer' },
  { label: 'Hotels & hospitality', term: 'hotel hospitality procurement' },
  { label: 'Government & public tenders', term: 'government tender' },
];

export const DEFAULT_INDUSTRY_TERMS = ['importer distributor', 'wholesaler trader'];

export function industryLabel(term: string): string {
  const preset = INDUSTRY_PRESETS.find((item) => item.term === term);
  if (preset) return preset.label;
  return term.replace(/\b\w/g, (letter) => letter.toUpperCase());
}
