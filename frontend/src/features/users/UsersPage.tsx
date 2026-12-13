import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { KeyRound, Plus, Power, Trash2 } from 'lucide-react';
import { Badge, EmptyState, ErrorNotice, Field, Modal, PageHeading, Panel, Remote, SubmitButton } from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import type { ManagedUser, Role } from '../../types';
import { useAuth } from '../auth/context';

const ROLES: Role[] = ['admin', 'analyst', 'sales', 'viewer'];

function useUserAction<T>(request: (input: T) => Promise<unknown>, onDone?: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: request,
    onSuccess: () => { void client.invalidateQueries({ queryKey: ['users'] }); void client.invalidateQueries({ queryKey: ['audit'] }); onDone?.(); },
  });
}

function CreateUserForm({ onClose }: { onClose: () => void }) {
  const create = useUserAction((body: { email: string; role: Role; password: string }) => api('/users', { method: 'POST', body }), onClose);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({ email: String(data.get('email')).trim(), role: data.get('role') as Role, password: String(data.get('password')) });
  }
  return (
    <form className="form-stack" onSubmit={submit}>
      <ErrorNotice error={create.error} />
      <Field label="Email"><input name="email" type="email" required autoComplete="off" /></Field>
      <Field label="Role"><select name="role" defaultValue="analyst">{ROLES.map((r) => <option key={r} value={r}>{r}</option>)}</select></Field>
      <Field label="Initial password" hint="At least 12 characters. Share it with the user privately."><input name="password" type="password" required minLength={12} maxLength={256} autoComplete="new-password" /></Field>
      <div className="form-actions">
        <button className="button secondary" type="button" onClick={onClose}>Cancel</button>
        <SubmitButton pending={create.isPending}>Create user</SubmitButton>
      </div>
    </form>
  );
}

function ResetPasswordForm({ user, onClose }: { user: ManagedUser; onClose: () => void }) {
  const reset = useUserAction((body: { password: string }) => api(`/users/${encodeURIComponent(user.id)}/password`, { method: 'POST', body }), onClose);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    reset.mutate({ password: String(new FormData(event.currentTarget).get('password')) });
  }
  return (
    <form className="form-stack" onSubmit={submit}>
      <p className="muted">Set a new password for <strong>{user.email}</strong>. They will be signed out everywhere.</p>
      <ErrorNotice error={reset.error} />
      <Field label="New password" hint="At least 12 characters."><input name="password" type="password" required minLength={12} maxLength={256} autoComplete="new-password" /></Field>
      <div className="form-actions">
        <button className="button secondary" type="button" onClick={onClose}>Cancel</button>
        <SubmitButton pending={reset.isPending}>Reset password</SubmitButton>
      </div>
    </form>
  );
}

function ConfirmDelete({ user, onClose }: { user: ManagedUser; onClose: () => void }) {
  const remove = useUserAction(() => api(`/users/${encodeURIComponent(user.id)}`, { method: 'DELETE' }), onClose);
  return (
    <div className="form-stack">
      <p>Permanently delete <strong>{user.email}</strong>? This cannot be undone. Only accounts with no activity can be deleted; anyone who has signed in or run searches must be disabled instead so the audit history stays attributable.</p>
      <ErrorNotice error={remove.error} />
      <div className="form-actions">
        <button className="button secondary" type="button" onClick={onClose}>Cancel</button>
        <button className="button primary" type="button" disabled={remove.isPending} onClick={() => remove.mutate(undefined)}>{remove.isPending ? 'Deleting…' : 'Delete user'}</button>
      </div>
    </div>
  );
}

type Dialog = { kind: 'create' } | { kind: 'reset' | 'delete'; user: ManagedUser } | null;

function UserRow({ user, self, open }: { user: ManagedUser; self: boolean; open: (d: Dialog) => void }) {
  const update = useUserAction((body: { role?: Role; active?: boolean }) => api(`/users/${encodeURIComponent(user.id)}`, { method: 'PATCH', body }));
  return (
    <tr>
      <td className="break-word"><strong>{user.email}</strong>{self && <> <Badge tone="navy">You</Badge></>}{update.error && <ErrorNotice error={update.error} />}</td>
      <td>
        <select aria-label={`Role for ${user.email}`} value={user.role} disabled={self || update.isPending} onChange={(e) => {
          const role = e.target.value as Role;
          if (role === 'admin' && !window.confirm(`Give ${user.email} full administrator access?`)) return;
          update.mutate({ role });
        }}>
          {ROLES.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </td>
      <td><Badge tone={user.active ? 'good' : 'bad'}>{user.active ? 'Active' : 'Disabled'}</Badge></td>
      <td>{dateTime(user.created_at)}</td>
      <td>
        <div className="form-actions">
          <button type="button" className="button secondary" disabled={self || update.isPending} onClick={() => update.mutate({ active: !user.active })}><Power size={15} aria-hidden="true" />{user.active ? 'Disable' : 'Enable'}</button>
          <button type="button" className="button secondary" onClick={() => open({ kind: 'reset', user })}><KeyRound size={15} aria-hidden="true" />Reset password</button>
          <button type="button" className="button secondary" disabled={self} onClick={() => open({ kind: 'delete', user })}><Trash2 size={15} aria-hidden="true" />Delete</button>
        </div>
      </td>
    </tr>
  );
}

export function UsersPage() {
  const { session } = useAuth();
  const [dialog, setDialog] = useState<Dialog>(null);
  const query = useQuery({ queryKey: ['users'], queryFn: ({ signal }) => api<ManagedUser[]>('/users', { signal }), enabled: session?.role === 'admin' });
  if (session?.role !== 'admin') return <EmptyState title="Administrators only">You need an administrator role to manage users.</EmptyState>;
  const close = () => setDialog(null);
  return (
    <>
      <PageHeading eyebrow="WORKSPACE / USERS" title="Users" description="Create accounts, change roles, reset passwords, and disable or remove access."
        action={<button type="button" className="button primary" onClick={() => setDialog({ kind: 'create' })}><Plus size={16} aria-hidden="true" />Add user</button>} />
      <Panel title="Accounts" description="Disabled users are signed out immediately and cannot sign in.">
        <Remote query={query}>{(users) => users.length ? (
          <div className="table-scroll" role="region" aria-label="User accounts" tabIndex={0}>
            <table>
              <caption className="sr-only">User accounts</caption>
              <thead><tr><th scope="col">Email</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col">Created</th><th scope="col">Actions</th></tr></thead>
              <tbody>{users.map((u) => <UserRow key={u.id} user={u} self={u.id === session.id} open={setDialog} />)}</tbody>
            </table>
          </div>
        ) : <EmptyState title="No users">Add the first user.</EmptyState>}</Remote>
      </Panel>
      {dialog?.kind === 'create' && <Modal title="Add user" onClose={close}><CreateUserForm onClose={close} /></Modal>}
      {dialog?.kind === 'reset' && <Modal title="Reset password" onClose={close}><ResetPasswordForm user={dialog.user} onClose={close} /></Modal>}
      {dialog?.kind === 'delete' && <Modal title="Delete user" onClose={close}><ConfirmDelete user={dialog.user} onClose={close} /></Modal>}
    </>
  );
}
