import { useEffect } from 'react';
import { Navigate, Outlet, Route, Routes, useLocation, Link } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { EmptyState, ErrorNotice, Loading } from './components/ui';
import { useAuth } from './features/auth/context';
import { LoginPage } from './features/auth/LoginPage';
import { DashboardPage } from './features/dashboard/DashboardPage';
import { BuyersPage } from './features/buyers/BuyersPage';
import { BuyerDetailPage } from './features/buyers/BuyerDetailPage';
import { ProductsPage } from './features/products/ProductsPage';
import { DiscoveryPage } from './features/discovery/DiscoveryPage';
import { DemandPage } from './features/demand/DemandPage';
import { EmailTesterPage } from './features/email/EmailTesterPage';
import { SettingsPage } from './features/settings/SettingsPage';
import { UsersPage } from './features/users/UsersPage';

function ProtectedRoute() {
  const { session } = useAuth();
  const location = useLocation();
  return session ? <Outlet /> : <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}` }} />;
}

export function App() {
  const { loading, error, refresh } = useAuth();
  const location = useLocation();
  useEffect(() => {
    const section = location.pathname.split('/')[1] || 'overview';
    document.title = `${section.charAt(0).toUpperCase()}${section.slice(1).replace(/-/g, ' ')} · Granite`;
    document.getElementById('main-content')?.focus();
    window.scrollTo({ top: 0 });
  }, [location.pathname]);
  if (loading) return <main className="boot-screen"><Loading label="Opening your workspace…" /></main>;
  if (error) return <main className="boot-screen"><div className="panel boot-panel"><h1>Workspace unavailable</h1><p className="muted">The workspace API could not load your session. Please check connection and try again.</p><ErrorNotice error={error} retry={() => { void refresh(); }} /></div></main>;
  return <Routes><Route path="/login" element={<LoginPage />} /><Route element={<ProtectedRoute />}><Route element={<AppShell />}><Route index element={<DashboardPage />} /><Route path="buyers" element={<BuyersPage />} /><Route path="buyers/:id" element={<BuyerDetailPage />} /><Route path="products" element={<ProductsPage />} /><Route path="demand" element={<DemandPage />} /><Route path="discovery" element={<DiscoveryPage />} /><Route path="email-tester" element={<EmailTesterPage />} /><Route path="settings" element={<SettingsPage />} /><Route path="users" element={<UsersPage />} /><Route path="*" element={<EmptyState title="This page isn’t here" action={<Link className="button primary" to="/">Back to overview</Link>}>Use the workspace navigation to find your records.</EmptyState>} /></Route></Route></Routes>;
}