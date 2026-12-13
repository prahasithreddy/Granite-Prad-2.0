import { useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Mail,
  RefreshCw,
  RotateCcw,
  Send,
  Server,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { Badge, EmptyState, PageHeading, Panel } from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import type { EmailConfig, EmailLog, EmailTemplateResponse, SendEmailResult } from '../../types';

export function EmailTesterPage() {
  const client = useQueryClient();

  // SMTP configuration query
  const configQuery = useQuery({
    queryKey: ['email-config'],
    queryFn: ({ signal }) => api<EmailConfig>('/emails/config', { signal }),
  });

  // Recent logs query
  const logsQuery = useQuery({
    queryKey: ['email-logs'],
    queryFn: ({ signal }) => api<EmailLog[]>('/emails/logs?limit=30', { signal }),
  });

  // Default template query
  const templateQuery = useQuery({
    queryKey: ['email-template', 'tester'],
    queryFn: ({ signal }) => api<EmailTemplateResponse>('/emails/template', { signal }),
  });

  // Form states - fully editable
  const [recipientEmail, setRecipientEmail] = useState('');
  const [recipientName, setRecipientName] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');

  // Execution states
  const [sending, setSending] = useState(false);
  const [lastResult, setLastResult] = useState<SendEmailResult | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Auto-fill form once default template is loaded
  useEffect(() => {
    if (templateQuery.data && !subject && !body) {
      setSubject(templateQuery.data.subject);
      setBody(templateQuery.data.body);
    }
  }, [templateQuery.data, subject, body]);

  function resetToDefaultTemplate() {
    if (templateQuery.data) {
      setSubject(templateQuery.data.subject);
      setBody(templateQuery.data.body);
    } else {
      setSubject('Granite Intelligence Platform - Outbound SMTP Test Email');
      setBody(
        `Hello,\n\nThis is a test email sent from the Granite Buyer Intelligence & Outreach Platform.\n\nGateway: smtp.office365.com:587 (STARTTLS)\nSender: Business@pradpteltd.com\n\nIf you received this message, the email delivery pipeline is operational.\n\nBest regards,\nGranite Intelligence Team\nPrad Pte Ltd`
      );
    }
    setFormError(null);
  }

  function setPitchTemplate() {
    setSubject('Inquiry: Premium Indian Granite Slabs & Tile Supply - Prad Pte Ltd');
    setBody(
      `Dear Procurement Lead,\n\nI hope this email finds you well.\n\nI am reaching out from Prad Pte Ltd (Goldline Granite), direct Indian processor and exporter of premium granite and natural stone architectural elements.\n\nOur quarry-direct supply highlights:\n• High-demand varieties: Absolute Black, Black Galaxy, Tan Brown, Steel Grey, Viscon White.\n• Custom finishes: Polished, Flamed, Honed, Leathered, and Bush Hammered.\n• Rigorous quality control: Calibration tolerance ±1mm, zero cracks, seaworthy fumigated packaging.\n\nWould you be open to reviewing our latest container price list and digital product catalogue?\n\nWarm regards,\n\nExport Sales Division\nPrad Pte Ltd / Goldline Granite\nEmail: Business@pradpteltd.com`
    );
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
        },
      });
      setLastResult(res);
      void client.invalidateQueries({ queryKey: ['email-logs'] });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to send test email.';
      setLastResult({
        success: false,
        message: msg,
        log: {
          id: 'error',
          recipient_email: cleanEmail,
          recipient_name: recipientName.trim(),
          subject: subject.trim(),
          body: body.trim(),
          sender_email: configQuery.data?.smtp_from_email || 'Business@pradpteltd.com',
          status: 'failed',
          error_message: msg,
          created_at: new Date().toISOString(),
        },
      });
    } finally {
      setSending(false);
    }
  }

  const isConfigured = configQuery.data?.configured ?? false;

  return (
    <div className="email-tester-page" style={{ maxWidth: '1280px', margin: '0 auto' }}>
      <PageHeading
        eyebrow="SYSTEM / EMAIL OUTREACH & TESTING"
        title="Email Testing & Gateway Diagnostics"
        description="Verify outbound SMTP delivery via Office 365, test custom recipients, and customize outreach subjects and message bodies in real time."
        action={
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <button
              type="button"
              className="button secondary"
              onClick={() => {
                void configQuery.refetch();
                void logsQuery.refetch();
              }}
              title="Refresh SMTP status and activity log"
            >
              <RefreshCw size={15} />
              Refresh
            </button>
          </div>
        }
      />

      {/* Gateway Overview Card */}
      <Panel
        title="SMTP Gateway Configuration"
        description="Active mail transport credentials loaded securely from server environment."
      >
        <div className="panel-content">
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
            <div className="stat-card" style={{ padding: '18px 20px', background: '#f8fafc', borderRadius: '10px', border: '1px solid #e2e8f0' }}>
              <span className="small muted" style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Server size={14} /> SMTP Server
              </span>
              <strong style={{ fontSize: '1.05rem', marginTop: '6px', display: 'block', color: 'var(--ink)' }}>
                {configQuery.data?.smtp_host || 'smtp.office365.com'}:{configQuery.data?.smtp_port || 587}
              </strong>
              <span className="small muted" style={{ marginTop: '4px', display: 'block' }}>Encryption: STARTTLS (Port 587)</span>
            </div>

            <div className="stat-card" style={{ padding: '18px 20px', background: '#f8fafc', borderRadius: '10px', border: '1px solid #e2e8f0' }}>
              <span className="small muted" style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Mail size={14} /> Sender Mailbox
              </span>
              <strong style={{ fontSize: '1.05rem', marginTop: '6px', display: 'block', wordBreak: 'break-all', color: 'var(--ink)' }}>
                {configQuery.data?.smtp_user || 'Business@pradpteltd.com'}
              </strong>
              <span className="small muted" style={{ marginTop: '4px', display: 'block' }}>{configQuery.data?.smtp_from_name || 'Prad Pte Ltd'}</span>
            </div>

            <div className="stat-card" style={{ padding: '18px 20px', background: '#f8fafc', borderRadius: '10px', border: '1px solid #e2e8f0' }}>
              <span className="small muted" style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <ShieldCheck size={14} /> Gateway Status
              </span>
              <div style={{ marginTop: '8px' }}>
                {isConfigured ? (
                  <Badge tone="good">Configured &amp; Active</Badge>
                ) : (
                  <Badge tone="amber">Credentials Pending</Badge>
                )}
              </div>
              <span className="small muted" style={{ marginTop: '6px', display: 'block' }}>
                Microsoft 365 Exchange Online
              </span>
            </div>
          </div>
        </div>
      </Panel>

      {/* Main Email Testing Composer */}
      <Panel
        title="Compose & Send Test Email"
        description="Provide any recipient email address. The subject and body are auto-filled and fully editable before sending."
        action={
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="button secondary small-button"
              onClick={setPitchTemplate}
              title="Load Granite B2B sales pitch template"
            >
              Sales Pitch Template
            </button>
            <button
              type="button"
              className="button secondary small-button"
              onClick={resetToDefaultTemplate}
              title="Reset to default test ping template"
            >
              <RotateCcw size={13} />
              Reset
            </button>
          </div>
        }
      >
        <div className="panel-content">
          <form onSubmit={handleSend} style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
            {formError && (
              <div className="notice" style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c' }}>
                <AlertCircle size={18} style={{ flexShrink: 0 }} />
                <div>
                  <strong>Validation Error</strong>
                  <p style={{ margin: 0 }}>{formError}</p>
                </div>
              </div>
            )}

            {lastResult && (
              <div
                className="notice"
                style={{
                  background: lastResult.success ? '#f0fdf4' : '#fffbeb',
                  border: `1px solid ${lastResult.success ? '#bbf7d0' : '#fde68a'}`,
                  color: lastResult.success ? '#15803d' : '#92400e',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '10px',
                  padding: '16px 18px',
                  borderRadius: '8px',
                }}
              >
                <div style={{ display: 'flex', gap: '12px', alignItems: 'flex-start' }}>
                  {lastResult.success ? (
                    <CheckCircle2 size={24} style={{ color: '#16a34a', flexShrink: 0, marginTop: '2px' }} />
                  ) : (
                    <AlertCircle size={24} style={{ color: '#d97706', flexShrink: 0, marginTop: '2px' }} />
                  )}
                  <div style={{ flex: 1 }}>
                    <strong style={{ fontSize: '0.98rem' }}>
                      {lastResult.success ? 'Email Sent Successfully!' : 'Delivery Attempt Notice'}
                    </strong>
                    <p style={{ margin: '4px 0 0 0', fontSize: '0.88rem', lineHeight: '1.5' }}>
                      {lastResult.message}
                    </p>
                  </div>
                </div>

                {lastResult.message.includes('5.7.139') && (
                  <div
                    style={{
                      marginTop: '6px',
                      padding: '14px 16px',
                      background: '#ffffff',
                      borderRadius: '8px',
                      border: '1px solid #fcd34d',
                      fontSize: '0.84rem',
                      color: '#78350f',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '8px' }}>
                      <ShieldAlert size={18} style={{ color: '#d97706', flexShrink: 0 }} />
                      <strong style={{ fontSize: '0.9rem' }}>How to fix Microsoft 365 SmtpClientAuthentication error:</strong>
                    </div>
                    <ol style={{ margin: '0 0 10px 0', paddingLeft: '22px', lineHeight: '1.65' }}>
                      <li>
                        Log in to <strong>Microsoft 365 Admin Center</strong> (
                        <a href="https://admin.microsoft.com" target="_blank" rel="noreferrer" style={{ textDecoration: 'underline', fontWeight: 600, color: '#92400e' }}>
                          admin.microsoft.com <ExternalLink size={12} style={{ display: 'inline' }} />
                        </a>
                        ).
                      </li>
                      <li>
                        Go to <strong>Users</strong> &gt; <strong>Active users</strong> &gt; Select <strong>Business@pradpteltd.com</strong>.
                      </li>
                      <li>
                        Under the <strong>Mail</strong> tab, click <strong>Manage email apps</strong>.
                      </li>
                      <li>
                        Check <strong>Authenticated SMTP</strong> and click <strong>Save changes</strong>.
                      </li>
                    </ol>
                    <div style={{ padding: '8px 12px', background: '#fef3c7', borderRadius: '6px', fontSize: '0.78rem' }}>
                      <strong>Note:</strong> Microsoft 365 Exchange Online typically takes 2 to 10 minutes to propagate SMTP authentication permissions globally after saving. Once saved, click <em>Send Email Now</em> again.
                    </div>
                  </div>
                )}
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '18px' }}>
              <div className="field">
                <label htmlFor="test-recipient-email" style={{ fontWeight: 600, fontSize: '0.88rem' }}>
                  Recipient Email Address <span style={{ color: '#ef4444' }}>*</span>
                </label>
                <input
                  id="test-recipient-email"
                  type="email"
                  required
                  value={recipientEmail}
                  onChange={(e) => setRecipientEmail(e.target.value)}
                  placeholder="e.g. buyer@example.com or your-email@domain.com"
                  style={{
                    width: '100%',
                    padding: '10px 14px',
                    borderRadius: '7px',
                    border: '1px solid #cbd5e1',
                    fontSize: '0.9rem',
                  }}
                />
                <span className="small muted">The email will be delivered to this address.</span>
              </div>

              <div className="field">
                <label htmlFor="test-recipient-name" style={{ fontWeight: 600, fontSize: '0.88rem' }}>
                  Recipient Name (Optional)
                </label>
                <input
                  id="test-recipient-name"
                  type="text"
                  value={recipientName}
                  onChange={(e) => setRecipientName(e.target.value)}
                  placeholder="e.g. John Doe / Procurement Manager"
                  style={{
                    width: '100%',
                    padding: '10px 14px',
                    borderRadius: '7px',
                    border: '1px solid #cbd5e1',
                    fontSize: '0.9rem',
                  }}
                />
                <span className="small muted">Used in the message salutation.</span>
              </div>
            </div>

            <div className="field">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                <label htmlFor="test-subject" style={{ fontWeight: 600, fontSize: '0.88rem' }}>
                  Subject Line (Auto-filled &amp; Editable) <span style={{ color: '#ef4444' }}>*</span>
                </label>
                <span className="badge neutral" style={{ fontSize: '0.7rem' }}>Auto-filled</span>
              </div>
              <input
                id="test-subject"
                type="text"
                required
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Email subject..."
                style={{
                  width: '100%',
                  padding: '10px 14px',
                  borderRadius: '7px',
                  border: '1px solid #cbd5e1',
                  fontSize: '0.9rem',
                  fontWeight: 500,
                }}
              />
            </div>

            <div className="field">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                <label htmlFor="test-body" style={{ fontWeight: 600, fontSize: '0.88rem' }}>
                  Email Body (Auto-filled &amp; Editable) <span style={{ color: '#ef4444' }}>*</span>
                </label>
                <span className="badge neutral" style={{ fontSize: '0.7rem' }}>Auto-filled</span>
              </div>
              <textarea
                id="test-body"
                required
                rows={12}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder="Write your email content here..."
                style={{
                  width: '100%',
                  padding: '14px',
                  borderRadius: '7px',
                  border: '1px solid #cbd5e1',
                  fontSize: '0.88rem',
                  lineHeight: '1.6',
                  fontFamily: 'inherit',
                  resize: 'vertical',
                }}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '6px', flexWrap: 'wrap', gap: '12px' }}>
              <span className="small muted" style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                <ShieldCheck size={14} style={{ color: '#16a34a' }} />
                Sends via <strong>Business@pradpteltd.com</strong> (Office 365 STARTTLS)
              </span>

              <button
                type="submit"
                className="button primary"
                disabled={sending}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '8px',
                  padding: '11px 26px',
                  fontSize: '0.95rem',
                  fontWeight: 600,
                }}
              >
                {sending ? <RefreshCw size={17} className="spin" /> : <Send size={17} />}
                {sending ? 'Sending Email via Office 365…' : 'Send Email Now'}
              </button>
            </div>
          </form>
        </div>
      </Panel>

      {/* Outbound Email Activity Logs */}
      <Panel
        title="Recent Outbound Email Activity"
        description="History of outreach and test emails dispatched through the system."
      >
        <div className="panel-content" style={{ padding: '0' }}>
          {logsQuery.isLoading ? (
            <div style={{ padding: '24px' }}>
              <p className="small muted">Loading activity log…</p>
            </div>
          ) : logsQuery.data && logsQuery.data.length > 0 ? (
            <div
              className="table-scroll"
              role="region"
              aria-label="Recent email activity"
              tabIndex={0}
              style={{ overflowX: 'auto', width: '100%' }}
            >
              <table style={{ width: '100%', minWidth: '920px', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ background: '#fafbf9', borderBottom: '1px solid #edf0e9' }}>
                    <th scope="col" style={{ width: '90px', padding: '14px 18px', textAlign: 'left' }}>Status</th>
                    <th scope="col" style={{ width: '220px', padding: '14px 18px', textAlign: 'left' }}>Recipient</th>
                    <th scope="col" style={{ width: '220px', padding: '14px 18px', textAlign: 'left' }}>Subject</th>
                    <th scope="col" style={{ width: '170px', padding: '14px 18px', textAlign: 'left' }}>Sender</th>
                    <th scope="col" style={{ width: '140px', padding: '14px 18px', textAlign: 'left' }}>Date / Time</th>
                    <th scope="col" style={{ minWidth: '260px', padding: '14px 18px', textAlign: 'left' }}>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {logsQuery.data.map((log) => (
                    <tr key={log.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                      <td style={{ padding: '14px 18px', verticalAlign: 'top' }}>
                        {log.status === 'sent' ? (
                          <Badge tone="good">Sent</Badge>
                        ) : (
                          <Badge tone="bad">Failed</Badge>
                        )}
                      </td>
                      <td style={{ padding: '14px 18px', verticalAlign: 'top' }}>
                        <strong style={{ fontSize: '0.86rem', display: 'block', color: 'var(--ink)' }}>
                          {log.recipient_email}
                        </strong>
                        {log.recipient_name && (
                          <span className="small muted" style={{ display: 'block', marginTop: '2px' }}>
                            {log.recipient_name}
                          </span>
                        )}
                      </td>
                      <td style={{ padding: '14px 18px', verticalAlign: 'top' }}>
                        <span style={{ fontSize: '0.84rem', fontWeight: 500, color: '#334155', display: 'block' }}>
                          {log.subject}
                        </span>
                      </td>
                      <td style={{ padding: '14px 18px', verticalAlign: 'top', fontSize: '0.8rem', color: '#64748b' }}>
                        {log.sender_email}
                      </td>
                      <td style={{ padding: '14px 18px', verticalAlign: 'top', fontSize: '0.8rem', whiteSpace: 'nowrap' }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: '#64748b' }}>
                          <Clock size={12} className="muted" />
                          {dateTime(log.created_at)}
                        </span>
                      </td>
                      <td style={{ padding: '14px 18px', verticalAlign: 'top' }}>
                        {log.error_message ? (
                          <div
                            style={{
                              padding: '8px 12px',
                              background: '#fef2f2',
                              border: '1px solid #fecaca',
                              borderRadius: '6px',
                              fontSize: '0.78rem',
                              color: '#991b1b',
                              lineHeight: '1.45',
                              wordBreak: 'normal',
                              overflowWrap: 'anywhere',
                            }}
                          >
                            <strong>Error:</strong> {log.error_message}
                          </div>
                        ) : (
                          <span style={{ color: '#15803d', fontWeight: 500, fontSize: '0.84rem' }}>
                            Delivered successfully
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div style={{ padding: '24px' }}>
              <EmptyState title="No emails dispatched yet">
                Send a test email above or reach out to buyer contacts to start recording delivery history.
              </EmptyState>
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}
