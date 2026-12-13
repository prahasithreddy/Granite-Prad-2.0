import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Mail,
  RefreshCw,
  RotateCcw,
  Send,
} from 'lucide-react';
import { Badge } from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import type { BuyerDetail, Contact, EmailLog, EmailTemplateResponse, SendEmailResult } from '../../types';

interface ContactEmailComposerProps {
  buyer: BuyerDetail;
  contact: Contact;
}

export function ContactEmailComposer({ buyer, contact }: ContactEmailComposerProps) {
  const client = useQueryClient();
  const [expanded, setExpanded] = useState(false);

  // Form states - fully editable
  const [recipientEmail, setRecipientEmail] = useState(contact.email || '');
  const [recipientName, setRecipientName] = useState(contact.name || '');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');

  // Status states
  const [sending, setSending] = useState(false);
  const [lastResult, setLastResult] = useState<SendEmailResult | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Fetch past logs for this contact
  const logsQuery = useQuery({
    queryKey: ['email-logs', contact.id],
    queryFn: ({ signal }) =>
      api<EmailLog[]>(`/emails/logs?contact_id=${encodeURIComponent(contact.id)}&limit=5`, { signal }),
    enabled: Boolean(contact.id),
  });

  // Fetch tailored template for this specific buyer & contact
  const templateQuery = useQuery({
    queryKey: ['email-template', buyer.id, contact.id],
    queryFn: ({ signal }) =>
      api<EmailTemplateResponse>(
        `/emails/template?buyer_id=${encodeURIComponent(buyer.id)}&contact_id=${encodeURIComponent(contact.id)}`,
        { signal }
      ),
    enabled: Boolean(buyer.id),
  });

  // Pre-fill subject and body when template is ready
  useEffect(() => {
    if (templateQuery.data) {
      if (!subject) setSubject(templateQuery.data.subject);
      if (!body) setBody(templateQuery.data.body);
      if (!recipientEmail && templateQuery.data.recipient_email) {
        setRecipientEmail(templateQuery.data.recipient_email);
      }
      if (!recipientName && templateQuery.data.recipient_name) {
        setRecipientName(templateQuery.data.recipient_name);
      }
    } else if (!subject && !body) {
      // Immediate local fallback
      const salutation = contact.name ? `Dear ${contact.name},` : `Dear Procurement Team at ${buyer.name},`;
      setSubject(`Inquiry: Premium Granite & Natural Stone Supply for ${buyer.name}`);
      setBody(
        `${salutation}\n\nI hope this email finds you well.\n\nI am writing to you from Prad Pte Ltd (Goldline Granite), direct processor and exporter of premium Indian granite slabs and natural stone elements.\n\nWe would love to introduce our direct factory supply capabilities to ${buyer.name}:\n• High-grade varieties: Absolute Black, Black Galaxy, Tan Brown, Steel Grey, Viscon White.\n• Custom finishes: Polished, Flamed, Honed, Leathered, Bush Hammered.\n• Rigorous QC: Calibrated thickness, zero crack inspection, fumigated seaworthy export crate packaging.\n\nCould we share our latest export pricing and digital catalogue with you?\n\nWarm regards,\n\nExport Division\nPrad Pte Ltd / Goldline Granite\nEmail: Business@pradpteltd.com`
      );
    }
  }, [templateQuery.data, buyer.name, contact.name]);

  function resetTemplate() {
    if (templateQuery.data) {
      setSubject(templateQuery.data.subject);
      setBody(templateQuery.data.body);
    } else {
      const salutation = contact.name ? `Dear ${contact.name},` : `Dear Procurement Team at ${buyer.name},`;
      setSubject(`Inquiry: Premium Granite & Natural Stone Supply for ${buyer.name}`);
      setBody(
        `${salutation}\n\nI hope this email finds you well.\n\nI am writing to you from Prad Pte Ltd (Goldline Granite), direct processor and exporter of premium Indian granite slabs and natural stone elements.\n\nWe would love to introduce our direct factory supply capabilities to ${buyer.name}:\n• High-grade varieties: Absolute Black, Black Galaxy, Tan Brown, Steel Grey, Viscon White.\n• Custom finishes: Polished, Flamed, Honed, Leathered, Bush Hammered.\n• Rigorous QC: Calibrated thickness, zero crack inspection, fumigated seaworthy export crate packaging.\n\nCould we share our latest export pricing and digital catalogue with you?\n\nWarm regards,\n\nExport Division\nPrad Pte Ltd / Goldline Granite\nEmail: Business@pradpteltd.com`
      );
    }
    setFormError(null);
  }

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    setLastResult(null);

    const cleanEmail = recipientEmail.trim();
    if (!cleanEmail || !cleanEmail.includes('@')) {
      setFormError('Please enter a valid recipient email address.');
      return;
    }
    if (!subject.trim()) {
      setFormError('Subject line cannot be empty.');
      return;
    }
    if (!body.trim()) {
      setFormError('Message body cannot be empty.');
      return;
    }

    setSending(true);
    try {
      const res = await api<SendEmailResult>('/emails/send', {
        method: 'POST',
        body: {
          recipient_email: cleanEmail,
          recipient_name: recipientName.trim(),
          subject: subject.trim(),
          body: body.trim(),
          buyer_id: buyer.id,
          contact_id: contact.id,
        },
      });

      setLastResult(res);
      void client.invalidateQueries({ queryKey: ['email-logs', contact.id] });
      void client.invalidateQueries({ queryKey: ['email-logs'] });
      void client.invalidateQueries({ queryKey: ['buyer', buyer.id] });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to send outreach email.';
      setLastResult({
        success: false,
        message: msg,
        log: {
          id: 'err',
          buyer_id: buyer.id,
          contact_id: contact.id,
          recipient_email: cleanEmail,
          recipient_name: recipientName.trim(),
          subject: subject.trim(),
          body: body.trim(),
          sender_email: 'Business@pradpteltd.com',
          status: 'failed',
          error_message: msg,
          created_at: new Date().toISOString(),
        },
      });
    } finally {
      setSending(false);
    }
  }

  const logs = logsQuery.data || [];
  const latestLog = logs[0];

  return (
    <div
      className="contact-email-section"
      style={{
        marginTop: '12px',
        padding: '12px',
        background: '#f8fafc',
        borderRadius: '8px',
        border: '1px solid #e2e8f0',
      }}
    >
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '8px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Mail size={16} style={{ color: 'var(--brand, #0f172a)' }} />
          <strong style={{ fontSize: '0.88rem' }}>Email Outreach</strong>
          {latestLog && (
            <Badge tone={latestLog.status === 'sent' ? 'good' : 'bad'}>
              {latestLog.status === 'sent' ? 'Sent' : 'Attempted'}{' '}
              {dateTime(latestLog.created_at)}
            </Badge>
          )}
        </div>

        <button
          type="button"
          className="button secondary small-button"
          onClick={() => setExpanded(!expanded)}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '0.8rem' }}
        >
          {expanded ? (
            <>
              Hide Email Composer <ChevronUp size={14} />
            </>
          ) : (
            <>
              <Send size={13} />
              {latestLog ? 'Send Follow-up Email' : 'Send Email'} <ChevronDown size={14} />
            </>
          )}
        </button>
      </div>

      {expanded && (
        <form onSubmit={handleSend} style={{ marginTop: '12px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {formError && (
            <div className="notice" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '8px 12px' }}>
              <AlertCircle size={16} />
              <span style={{ fontSize: '0.84rem' }}>{formError}</span>
            </div>
          )}

          {lastResult && (
            <div
              className="notice"
              style={{
                background: lastResult.success ? '#f0fdf4' : '#fffbeb',
                border: `1px solid ${lastResult.success ? '#bbf7d0' : '#fde68a'}`,
                color: lastResult.success ? '#15803d' : '#b45309',
                padding: '10px 12px',
                display: 'flex',
                gap: '8px',
                alignItems: 'flex-start',
              }}
            >
              {lastResult.success ? (
                <CheckCircle2 size={18} style={{ color: '#16a34a', flexShrink: 0, marginTop: '2px' }} />
              ) : (
                <AlertCircle size={18} style={{ color: '#d97706', flexShrink: 0, marginTop: '2px' }} />
              )}
              <div style={{ fontSize: '0.84rem' }}>
                <strong>{lastResult.success ? 'Email Sent Successfully!' : 'Delivery Notice'}</strong>
                <p style={{ margin: '2px 0 0 0' }}>{lastResult.message}</p>
                {lastResult.message.includes('5.7.139') && (
                  <p style={{ margin: '6px 0 0 0', fontSize: '0.78rem', color: '#78350f' }}>
                    Tip: Authenticated SMTP needs to be enabled for Business@pradpteltd.com in the Microsoft 365 Admin Center (Active Users &gt; Mail &gt; Manage email apps).
                  </p>
                )}
              </div>
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '10px' }}>
            <div>
              <label htmlFor={`email-to-${contact.id}`} style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                Recipient Email <span style={{ color: '#ef4444' }}>*</span>
              </label>
              <input
                id={`email-to-${contact.id}`}
                type="email"
                required
                value={recipientEmail}
                onChange={(e) => setRecipientEmail(e.target.value)}
                placeholder="buyer@example.com"
                style={{
                  width: '100%',
                  padding: '8px 10px',
                  borderRadius: '6px',
                  border: '1px solid #cbd5e1',
                  fontSize: '0.84rem',
                }}
              />
            </div>

            <div>
              <label htmlFor={`email-name-${contact.id}`} style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                Recipient Name
              </label>
              <input
                id={`email-name-${contact.id}`}
                type="text"
                value={recipientName}
                onChange={(e) => setRecipientName(e.target.value)}
                placeholder="Contact or Procurement Person"
                style={{
                  width: '100%',
                  padding: '8px 10px',
                  borderRadius: '6px',
                  border: '1px solid #cbd5e1',
                  fontSize: '0.84rem',
                }}
              />
            </div>
          </div>

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
              <label htmlFor={`email-subj-${contact.id}`} style={{ fontSize: '0.8rem', fontWeight: 600 }}>
                Subject (Editable) <span style={{ color: '#ef4444' }}>*</span>
              </label>
              <button
                type="button"
                onClick={resetTemplate}
                style={{
                  background: 'none',
                  border: 'none',
                  padding: 0,
                  color: '#64748b',
                  fontSize: '0.75rem',
                  cursor: 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px',
                }}
              >
                <RotateCcw size={11} /> Reset Template
              </button>
            </div>
            <input
              id={`email-subj-${contact.id}`}
              type="text"
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Outreach subject..."
              style={{
                width: '100%',
                padding: '8px 10px',
                borderRadius: '6px',
                border: '1px solid #cbd5e1',
                fontSize: '0.84rem',
                fontWeight: 500,
              }}
            />
          </div>

          <div>
            <label htmlFor={`email-body-${contact.id}`} style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
              Email Body (Editable) <span style={{ color: '#ef4444' }}>*</span>
            </label>
            <textarea
              id={`email-body-${contact.id}`}
              required
              rows={9}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Write your email pitch here..."
              style={{
                width: '100%',
                padding: '10px',
                borderRadius: '6px',
                border: '1px solid #cbd5e1',
                fontSize: '0.84rem',
                lineHeight: '1.5',
                fontFamily: 'inherit',
                resize: 'vertical',
              }}
            />
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '4px' }}>
            <span className="small muted" style={{ fontSize: '0.76rem' }}>
              Dispatches via <strong>Business@pradpteltd.com</strong> (Office 365)
            </span>

            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                className="button secondary small-button"
                onClick={() => setExpanded(false)}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="button primary small-button"
                disabled={sending}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}
              >
                {sending ? <RefreshCw size={13} className="spin" /> : <Send size={13} />}
                {sending ? 'Sending…' : 'Send Email'}
              </button>
            </div>
          </div>

          {logs.length > 0 && (
            <div style={{ marginTop: '8px', borderTop: '1px solid #e2e8f0', paddingTop: '8px' }}>
              <p className="small muted" style={{ margin: '0 0 6px 0', fontWeight: 600, fontSize: '0.74rem' }}>
                Previous Outreach to this Contact ({logs.length})
              </p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                {logs.slice(0, 3).map((item) => (
                  <div
                    key={item.id}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      fontSize: '0.76rem',
                      color: '#475569',
                      padding: '4px 6px',
                      background: '#fff',
                      borderRadius: '4px',
                      border: '1px solid #e2e8f0',
                    }}
                  >
                    <span>
                      <strong style={{ color: item.status === 'sent' ? '#15803d' : '#b91c1c' }}>
                        {item.status.toUpperCase()}
                      </strong>{' '}
                      · {item.subject}
                    </span>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                      <Clock size={11} className="muted" />
                      {dateTime(item.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </form>
      )}
    </div>
  );
}
