import { useState, type FormEvent } from 'react';
import { Layers3, LockKeyhole, ArrowRight, Database, FileCheck2, ShieldCheck } from 'lucide-react';
import { Navigate, useLocation } from 'react-router-dom';
import { ErrorNotice, Field } from '../../components/ui';
import { useAuth } from './context';

export function LoginPage() {
  const { session, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const state = location.state as { from?: string } | null;
  const destination = state?.from?.startsWith('/') && !state.from.startsWith('//') && !state.from.startsWith('/login') ? state.from : '/';
  if (session) return <Navigate to={destination} replace />;
  async function submit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try { await login(email.trim(), password); }
    catch (cause) { setError(cause instanceof Error ? cause : new Error('Sign-in failed.')); }
    finally { setPassword(''); setPending(false); }
  }
  return <main className="login-page"><section className="login-story"><a className="brand" href="/login"><span className="brand-mark"><Layers3 size={25} /></span><span>granite<span className="brand-caption">BUYER INTELLIGENCE</span></span></a><div className="login-story-body"><p className="eyebrow">A clearer view of your market</p><h1>Good decisions.<br /><span>Grounded in evidence.</span></h1><p>A considered workspace for discovering buyers, reviewing sources, and understanding product fit.</p><div className="principles"><span><Database size={18} />Private records</span><span><FileCheck2 size={18} />Traceable evidence</span><span><ShieldCheck size={18} />Human-led review</span></div></div><p className="login-footnote">Your data is private and secure. Enterprise-grade AI operates with strict confidentiality.</p></section><section className="login-form-side"><div className="login-form-wrap"><div className="login-lock"><LockKeyhole size={22} /></div><p className="eyebrow">YOUR PRIVATE WORKSPACE</p><h2>Welcome back.</h2><p className="muted">Sign in to your buyer intelligence workspace.</p><form onSubmit={(event) => { void submit(event); }} className="form-stack"><ErrorNotice error={error} /><Field label="Email address"><input type="email" name="email" autoComplete="username" required value={email} onChange={(event) => setEmail(event.target.value)} /></Field><Field label="Password"><input type="password" name="password" autoComplete="current-password" required value={password} onChange={(event) => setPassword(event.target.value)} /></Field><button type="submit" className="button primary full-width" disabled={pending}>{pending ? 'Signing in…' : 'Sign in'}<ArrowRight size={17} aria-hidden="true" /></button></form><aside className="setup-note"><strong>First time here?</strong><p>Contact your workspace administrator to set up your account. Secure role-based access control enabled.</p></aside><p className="small muted login-security">Cookie-based sign-in. Enterprise authentication with strict data protection.</p></div></section></main>;
}