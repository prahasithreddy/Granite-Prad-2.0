import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ClipboardCheck, ExternalLink, Mail, MapPin, Phone, Plus, RefreshCw, Sparkles } from 'lucide-react';
import { Badge, Disclosure, EmptyState, ErrorNotice, FitBadge, Modal, PageHeading, Panel, Remote, SourceLink } from '../../components/ui';
import { api } from '../../lib/api';
import { countries, dateTime, humanize } from '../../lib/format';
import { emailStatusLabel, emailStatusTone, fitLabel, fitTone, readinessLabel } from '../../lib/labels';
import { useAction } from '../../lib/query';
import type { AISummary, BuyerDetail, Job } from '../../types';
import { canEdit, useAuth } from '../auth/context';
import { useSettings } from '../settings/queries';
import { ContactForm } from './ContactForm';
import { ContactEmailComposer } from './ContactEmailComposer';

export function BuyerDetailPage() {
  const { id = '' } = useParams();
  const { session } = useAuth();
  const editable = canEdit(session?.role);
  const client = useQueryClient();
  const [addingContact, setAddingContact] = useState(false);
  const path = `/buyers/${encodeURIComponent(id)}`;
  const query = useQuery({ queryKey: ['buyer', id], queryFn: ({ signal }) => api<BuyerDetail>(path, { signal }) });
  const settings = useSettings();
  const assess = useAction<undefined, BuyerDetail>(`${path}/assess`, 'POST', (buyer) => client.setQueryData(['buyer', id], buyer));
  const summary = useAction<undefined, AISummary>(`${path}/ai-summary`, 'POST', (data) => client.setQueryData<BuyerDetail>(['buyer', id], (old) => old ? { ...old, ai_summary: data } : old));
  const refresh = useAction<undefined, Job>(`${path}/refresh`, 'POST', () => { void client.invalidateQueries({ queryKey: ['buyer', id] }); });
  return <><Link to="/buyers" className="back-link"><ArrowLeft size={16} />Back to buyers</Link><Remote query={query}>{(buyer) => <>
    <PageHeading eyebrow={`BUYER RECORD / ${countries[buyer.country]}`} title={buyer.name} description={buyer.description || 'No company description recorded yet.'}
      action={<div className="buyer-actions">
        {editable && <button className="button secondary" type="button" disabled={refresh.isPending || !buyer.website} title={buyer.website ? 'Check the company website again for the latest information' : 'Add a website to enable refresh'} onClick={() => refresh.mutate(undefined)}><RefreshCw size={15} />{refresh.isPending ? 'Refreshing…' : 'Refresh data'}</button>}
        {editable && <button className="button primary" type="button" disabled={assess.isPending} onClick={() => assess.mutate(undefined)}><ClipboardCheck size={17} />{assess.isPending ? 'Checking…' : 'Re-check this buyer'}</button>}
      </div>} />
    <ErrorNotice error={assess.error} /><ErrorNotice error={refresh.error} />
    {refresh.isSuccess && <p className="notice success" role="status">Refresh started. This can take a minute or two — reopen this page to see updates.</p>}
    <div className="buyer-meta">
      <FitBadge priority={buyer.priority} />
      <Badge>{buyer.buyer_category}</Badge>
      {buyer.website ? <SourceLink url={buyer.website}>Company website</SourceLink> : <span className="small muted">No website on file</span>}
      {buyer.address && (
        <span className="small" style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
          <MapPin size={13} className="muted" />
          <span>{buyer.address}</span>
        </span>
      )}
    </div>
    <div className="detail-grid"><div className="detail-main">
      <Panel title="Contacts" description="People, phone numbers, email addresses, social accounts and locations found for this company." action={editable && <button type="button" className="button secondary small-button" onClick={() => setAddingContact(true)}><Plus size={15} />Add contact</button>}>
        {buyer.contacts.length ? <div className="contact-list">{buyer.contacts.map((contact) => (
          <article key={contact.id} className="contact-item">
            <div className="row-between">
              <h3>
                {contact.name || (contact.role ? contact.role : (contact.phone ? 'Phone Contact' : (contact.social_url ? `${(contact.social_platform || 'Social').toUpperCase()} Link` : (contact.address ? 'Office Location' : 'Published contact'))))}
              </h3>
              <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                {contact.email && <Badge tone={emailStatusTone(contact.email_status)}>{emailStatusLabel(contact.email_status)}</Badge>}
                {contact.phone && <Badge tone="navy">Phone</Badge>}
                {contact.social_platform && <Badge tone="amber">{contact.social_platform.toUpperCase()}</Badge>}
                {contact.address && !contact.phone && !contact.email && <Badge tone="good">Address</Badge>}
              </div>
            </div>
            {contact.role && contact.name && <p className="small muted" style={{ marginTop: '2px', fontWeight: 500 }}>{contact.role}</p>}
            <div style={{ marginTop: '8px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
              {contact.phone && (
                <p style={{ display: 'flex', alignItems: 'center', gap: '7px', fontSize: '0.84rem' }}>
                  <Phone size={14} className="muted" />
                  <a href={`tel:${contact.phone.replace(/\s+/g, '')}`} className="text-link" style={{ fontWeight: 600 }}>{contact.phone}</a>
                </p>
              )}
              {contact.email && (
                <p style={{ display: 'flex', alignItems: 'center', gap: '7px', fontSize: '0.84rem' }}>
                  <Mail size={14} className="muted" />
                  <a href={`mailto:${contact.email}`} className="text-link">{contact.email}</a>
                </p>
              )}
              {contact.social_url && (
                <p style={{ display: 'flex', alignItems: 'center', gap: '7px', fontSize: '0.84rem' }}>
                  <ExternalLink size={14} className="muted" />
                  <a href={contact.social_url} target="_blank" rel="noreferrer noopener" className="text-link" style={{ wordBreak: 'break-all' }}>
                    {contact.social_url}
                  </a>
                </p>
              )}
              {contact.address && (
                <p style={{ display: 'flex', alignItems: 'flex-start', gap: '7px', fontSize: '0.84rem' }}>
                  <MapPin size={14} className="muted" style={{ marginTop: '3px', flexShrink: 0 }} />
                  <span>{contact.address}</span>
                </p>
              )}
            </div>
            <p className="small muted" style={{ marginTop: '7px' }}>{(!contact.name && contact.role && !contact.social_url) ? `${contact.role} · ` : ''}{dateTime(contact.created_at)}</p>
            <SourceLink url={contact.source_url} />
            {Boolean(contact.email) && <ContactEmailComposer buyer={buyer} contact={contact} />}
          </article>
        ))}</div> : <EmptyState title="No contacts yet">Add a contact you found, or refresh this record to check the website again.</EmptyState>}
        {buyer.contacts.length > 0 && !buyer.contacts.some((c) => Boolean(c.email)) && (
          <div style={{ marginTop: '14px', padding: '12px 16px', background: '#f8fafc', borderRadius: '8px', border: '1px solid #e2e8f0', fontSize: '0.82rem', color: '#64748b', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
            <span>No direct email address found for this company yet (only social links, phone, or office address recorded).</span>
            {editable && (
              <button type="button" className="button secondary small-button" onClick={() => setAddingContact(true)}>
                <Plus size={13} /> Add Email Contact
              </button>
            )}
          </div>
        )}
      </Panel>
      <Panel title="Product fit" description="Which of your products this company looks relevant to.">
        {buyer.matches.length ? <div className="match-list">{buyer.matches.map((match) => <article className="match-item" key={match.product_id}><div className="row-between"><h3><Link className="text-link" to="/products">{match.product_name}</Link></h3><Badge tone="amber">{match.level} match</Badge></div><ReasonList items={match.reasons} empty="No match reasons returned." /></article>)}</div> : <EmptyState title="No product matches yet">Configure products and refresh or re-check this buyer. A match only appears when we find real evidence.</EmptyState>}
      </Panel>
      <Panel title="Where this information came from" description="Every fact here links back to its original source.">
        <Disclosure label={`Show ${buyer.evidence.length} source ${buyer.evidence.length === 1 ? 'record' : 'records'}`}>
          {buyer.evidence.length ? <div className="evidence-list">{buyer.evidence.map((evidence) => <article className="evidence-item" key={evidence.id}><div className="row-between"><Badge tone={evidence.kind === 'FACT' ? 'navy' : 'amber'}>{evidence.kind === 'FACT' ? 'From source' : 'AI note'}</Badge><span className="small muted">{dateTime(evidence.collected_at)}</span></div><h3>{humanize(evidence.field)}</h3><p className="preserve-lines">{evidence.value}</p>{evidence.excerpt && evidence.excerpt !== evidence.value && <blockquote>{evidence.excerpt}</blockquote>}<SourceLink url={evidence.source_url} /></article>)}</div> : <EmptyState title="No source records yet">Nothing has been collected for this buyer yet.</EmptyState>}
        </Disclosure>
      </Panel>
    </div>
    <aside className="detail-aside">
      <Panel title="Overall read" description="A quick summary, not a guarantee of buying interest.">
        <div className="panel-status">
          <div className="simple-status"><span className={`status-dot ${fitTone(buyer.assessment.priority)}`} aria-hidden="true" /><strong>{fitLabel(buyer.assessment.priority)}</strong></div>
          <p className="small muted">{readinessLabel(buyer.assessment.missing_fields.length, buyer.assessment.priority)}</p>
        </div>
        <Disclosure label="Show scoring details">
          <div className="assessment-score"><div><span className="muted small">Quality score</span><strong>{buyer.assessment.quality_score}</strong></div><FitBadge priority={buyer.assessment.priority} /></div>
          <div className="panel-content"><h3>Why this result?</h3><ReasonList items={buyer.assessment.reasons} empty="No assessment reasons returned." /><h3>What would help</h3><ReasonList items={buyer.assessment.missing_fields.map(humanize)} empty="Nothing missing right now." /><div className="notice outreach-note" style={{ background: '#f0fdf4', borderColor: '#bbf7d0', color: '#166534' }}><Mail size={20} aria-hidden="true" style={{ color: '#16a34a' }} /><div><strong>Email outreach available</strong><p>Direct email sending via Office 365 is enabled. Send personalized outreach to any contact above, select several companies on the Buyers page for bulk outreach, or use the Email page.</p></div></div></div>
        </Disclosure>
      </Panel>
      <Panel title="AI note" description="An optional written summary. Always double-check it against the evidence above.">
        <div className="panel-content"><ErrorNotice error={settings.error} retry={() => { void settings.refetch(); }} /><ErrorNotice error={summary.error} />{buyer.ai_summary ? <p className="ai-text preserve-lines">{buyer.ai_summary.text}</p> : <p className="muted">No AI note has been generated yet.</p>}{buyer.ai_summary && <Disclosure label="Show note details"><p className="small muted">{buyer.ai_summary.model} · {dateTime(buyer.ai_summary.created_at)}</p></Disclosure>}<p className="small muted">Writing a note sends buyer information to a hosted AI service.</p>{editable && <button className="button secondary full-width" type="button" disabled={!settings.data?.groq_enabled || settings.isError || summary.isPending} onClick={() => summary.mutate(undefined)}><Sparkles size={16} />{summary.isPending ? 'Writing…' : buyer.ai_summary ? 'Write a new note' : 'Write an AI note'}</button>}{!settings.data?.groq_enabled && <p className="small muted">{settings.isPending ? 'Checking…' : 'AI notes are turned off. Enable this on the backend to use them.'}</p>}</div>
      </Panel>
      <Disclosure label="Show record details"><p className="small muted">Created {dateTime(buyer.created_at)}<br />Updated {dateTime(buyer.updated_at)}</p></Disclosure>
    </aside></div>{addingContact && editable && <Modal title="Add a sourced contact" onClose={() => setAddingContact(false)}><ContactForm buyerId={buyer.id} onClose={() => setAddingContact(false)} /></Modal>}</>}</Remote></>;
}

function ReasonList({ items, empty }: { items: string[]; empty: string }) {
  return items.length ? <ul className="reason-list">{items.map((reason, index) => <li key={`${index}-${reason}`}>{reason}</li>)}</ul> : <p className="small muted">{empty}</p>;
}