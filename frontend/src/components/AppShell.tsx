import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { ArrowDownToLine, Compass, LayoutDashboard, Layers3, LogOut, Mail, Menu, Package, Settings2, ShieldCheck, TrendingUp, UserCog, Users, X } from 'lucide-react';
import { useAuth } from '../features/auth/context';
import { API_BASE } from '../lib/api';
import { ErrorNotice } from './ui';

const navigation = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/buyers', label: 'Buyers', icon: Users },
  { to: '/products', label: 'Products', icon: Package },
  { to: '/demand', label: 'Market Demand', icon: TrendingUp },
  { to: '/discovery', label: 'Discovery', icon: Compass },
  { to: '/email-tester', label: 'Email', icon: Mail },
  { to: '/settings', label: 'Settings', icon: Settings2 },
  { to: '/users', label: 'Users', icon: UserCog, adminOnly: true },
];

export function AppShell() {
  const { session, logout } = useAuth();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const navigationRef = useRef<HTMLElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!menuOpen) return;
    const navigationElement = navigationRef.current;
    const menuButton = menuButtonRef.current;
    navigationElement?.querySelector<HTMLElement>('a')?.focus();
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMenuOpen(false);
        menuButton?.focus();
      }
    }
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('keydown', escape);
      if (navigationElement?.contains(document.activeElement)) menuButton?.focus();
    };
  }, [menuOpen]);
  const current = navigation.find((item) => item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to));
  async function signOut() {
    setSigningOut(true); setError(null);
    try { await logout(); }
    catch (cause) { setError(cause instanceof Error ? cause : new Error('Sign-out failed.')); }
    finally { setSigningOut(false); }
  }
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside ref={navigationRef} className={`sidebar ${menuOpen ? 'is-open' : ''}`}>
        <div className="sidebar-brand-row">
          <Link to="/" className="brand" onClick={() => setMenuOpen(false)}>
            <span className="brand-mark"><Layers3 size={24} /></span>
            <span>granite<span className="brand-caption">BUYER INTELLIGENCE</span></span>
          </Link>
          <button type="button" className="icon-button mobile-only" aria-label="Close navigation" onClick={() => setMenuOpen(false)}><X size={20} /></button>
        </div>
        <p className="nav-label">WORKSPACE</p>
        <nav id="workspace-navigation" aria-label="Main navigation">
          {navigation.filter((item) => !item.adminOnly || session?.role === 'admin').map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={() => setMenuOpen(false)}>
              <Icon size={19} aria-hidden="true" /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-card"><ShieldCheck size={19} /><div><strong>Verified Intelligence</strong><p>Evidence before outreach.</p></div></div>
          <div className="sidebar-user">
            <span className="avatar">{session?.email.charAt(0).toUpperCase()}</span>
            <div><span className="user-email">{session?.email}</span><span className="user-role">{session?.role}</span></div>
            <button className="icon-button" type="button" aria-label="Sign out" title="Sign out" disabled={signingOut} onClick={() => { void signOut(); }}><LogOut size={18} /></button>
          </div>
        </div>
      </aside>
      {menuOpen && <button type="button" className="nav-backdrop" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
      <div className="workspace">
        <header className="topbar">
          <div className="topbar-location">
            <button ref={menuButtonRef} type="button" className="icon-button mobile-only" aria-label="Open navigation" aria-expanded={menuOpen} aria-controls="workspace-navigation" onClick={() => setMenuOpen(!menuOpen)}><Menu size={22} /></button>
            <span className="muted topbar-workspace">Workspace</span><span className="topbar-divider">/</span><strong>{current?.label ?? 'Not found'}</strong>
          </div>
          <div className="topbar-actions">
            <span className="local-label"><span />Live Workspace</span>
            <a className="button secondary export-button" href={`${API_BASE}/exports/workbook`} download><ArrowDownToLine size={16} aria-hidden="true" /><span>Export Excel</span></a>
          </div>
        </header>
        <main id="main-content" className="main-content" tabIndex={-1}><ErrorNotice error={error} /><Outlet /></main>
        <footer className="workspace-footer"><span>GRANITE <span className="footer-dot">·</span> Evidence-first intelligence</span><span>Verified records. Considered decisions.</span></footer>
      </div>
    </div>
  );
}