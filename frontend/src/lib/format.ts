import { COUNTRIES_DICT, getCountryName } from './countries';

export const countries = COUNTRIES_DICT;
export { getCountryName };
export function dateTime(value: string | null) {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Not available' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}
const fieldLabels: Record<string, string> = {
  source_observation: 'Website Content Excerpt',
  discovery_provenance: 'Search Query Origin',
  country: 'Target Market Attribution',
};
export function humanize(value: string) { return fieldLabels[value] ?? value.replaceAll('_', ' '); }

export function httpUrl(value: string | null): string | null {
  if (!value) return null;
  try { const url = new URL(value); return ['http:', 'https:'].includes(url.protocol) ? url.href : null; }
  catch { return null; }
}
export function commaList(value: string): string[] {
  return [...new Set(value.split(',').map((item) => item.trim()).filter(Boolean))];
}