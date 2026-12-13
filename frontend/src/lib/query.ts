import { QueryClient, useMutation, useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from './api';

export function createQueryClient() {
  return new QueryClient({ defaultOptions: {
    queries: {
      staleTime: 20_000,
      retry: (count, error) => count < 1 && (!(error instanceof ApiError) || error.status >= 500 || error.status === 0),
      refetchOnWindowFocus: true,
    },
    mutations: { retry: false },
  } });
}

export function useAction<TInput, TResult>(path: string, method: 'POST' | 'PATCH' = 'POST', onSuccess?: (data: TResult) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: TInput) => api<TResult>(path, { method, body }),
    onSuccess: (data) => {
      // Invalidate cross-module counts, matches and evidence after every write.
      void client.invalidateQueries();
      onSuccess?.(data);
    },
  });
}