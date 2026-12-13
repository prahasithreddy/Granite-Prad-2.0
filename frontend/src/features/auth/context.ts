import { createContext, useContext } from 'react';
import type { Role, Session } from '../../types';

export interface AuthState {
  session: Session | null;
  loading: boolean;
  error: Error | null;
  refresh: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}
export const AuthContext = createContext<AuthState | null>(null);
export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('AuthProvider is required');
  return value;
}
export function canEdit(role: Role | undefined) { return role === 'admin' || role === 'analyst'; }