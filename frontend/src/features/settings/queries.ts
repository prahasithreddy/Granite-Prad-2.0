import { useQuery } from '@tanstack/react-query';
import { api } from '../../lib/api';
import type { Settings } from '../../types';

export function useSettings() {
  return useQuery({ queryKey: ['settings'], queryFn: ({ signal }) => api<Settings>('/settings', { signal }) });
}