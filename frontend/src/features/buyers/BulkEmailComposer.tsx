import { useEffect, useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { LoaderCircle, Send } from 'lucide-react';
import { Badge, ErrorNotice, Field } from '../../components/ui';
import { api } from '../../lib/api';
import { useAction } from '../../lib/query';
import type { BulkEmailPayload, BulkEmailResult, BulkTemplate, Buyer, EmailConfig, Product } from '../../types';

const PLACEHOLDER_HELP = '{{greeting_name}}, {{contact_name}}, {{company}}, {{country}}, {{product}}, {{sender_name}}, {{sender_email}}';

export function BulkEmailComposer({ buyers, products, initialProductId, onDone, onClose }: {
  buyers: Buyer[];
  products: Product[];
  initialProductId: string;
  onDone: () => void;
  onClose: () => void;
}) {
  const [productId, setProductId] = useState(initialProductId);
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [edited, setEdited] = useState(false);
  const [skipDays, setSkipDays] = useState(7);
  const [validation, setValidation] = useState<string | null>(null);
  const [result, setResult] = useState<BulkEmailResult | null>(null);

  const config = useQuery({ queryKey: ['email-config'], queryFn: ({ signal }) => api<EmailConfig>('/emails/config', { signal }) });
  const template = useQuery({
    queryKey: ['email-bulk-template', productId],
    queryFn: ({ signal }) => api<BulkTemplate>(`/emails/bulk-template?product_id=${encodeURIComponent(productId)}`, { signal }),
  });
  const send = useAction<BulkEmailPayload, BulkEmailResult>('/emails/bulk', 'POST', (data) => {
    setResult(data);
    onDone();
  });

  // Load the product's template until the user starts editing their own text.
  useEffect(() => {
    if (template.data && !edited) {
      setSubject(template.data.subject);
      setBody(template.data.body);
    }
  }, [template.data, edited]);

  const withEmail = buyers.filter((buyer) => buyer.primary_email);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!subject.trim() || !body.trim()) {
      setValidation('Subject and message are both required.');
      return;
    }
    if (!withEmail.length) {
      setValidation('None of the selected companies has an email address on record.');
      return;
    }
    setValidation(null);
    send.mutate({
      buyer_ids: buyers.map((buyer) => buyer.id),
      subject: subject.trim(),
      body: body.trim(),
      product_id: productId || null,
      skip_recent_days: skipDays,
    });
  }

  if (result) {
    return (
      <div className="form-stack">
        <p className={`notice ${result.failed ? 'error' : 'success'}`} role="status">
          {result.sent} sent · {result.failed} failed · {result.skipped} skipped
        </p>
        <div className="table-scroll" role="region" aria-label="Bulk email results" tabIndex={0}>
          <table>
            <caption className="sr-only">Result for each selected company</caption>
            <thead><tr><th scope="col">Company</th><th scope="col">Recipient</th><th scope="col">Result</th></tr></thead>
            <tbody>
              {result.results.map((row) => (
                <tr key={row.buyer_id}>
                  <td>{row.buyer_name || row.buyer_id}</td>
                  <td className="break-word">{row.recipient_email ?? '–'}</td>
                  <td>
                    <Badge tone={row.status === 'sent' ? 'good' : row.status === 'failed' ? 'bad' : 'neutral'}>{row.status}</Badge>
                    {row.status !== 'sent' && <p className="small muted">{row.message}</p>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="form-actions"><button className="button primary" type="button" onClick={onClose}>Done</button></div>
      </div>
    );
  }

  return (
    <form className="form-stack" onSubmit={submit}>
      <ErrorNotice error={send.error} />
      <ErrorNotice error={validation ? new Error(validation) : null} />
      {config.data && !config.data.configured && (
        <p className="notice" role="alert">Email sending is not configured on the server (SMTP password missing). Messages will be logged as failed until an administrator sets it in backend/.env.</p>
      )}
      <div>
        <p className="small muted">
          {withEmail.length} of {buyers.length} selected {buyers.length === 1 ? 'company has' : 'companies have'} an email address.
          {config.data ? ` Sending from ${config.data.smtp_from_name} <${config.data.smtp_from_email}>.` : ''}
        </p>
        <ul className="small" style={{ margin: '8px 0 0', paddingLeft: '18px', maxHeight: '120px', overflow: 'auto' }}>
          {buyers.map((buyer) => (
            <li key={buyer.id}>
              <strong>{buyer.name}</strong>{' – '}
              {buyer.primary_email ?? <span className="muted">no email, will be skipped</span>}
            </li>
          ))}
        </ul>
      </div>
      <div className="form-grid">
        <Field label="Product to introduce">
          <select value={productId} onChange={(event) => { setProductId(event.target.value); setEdited(false); }}>
            <option value="">Use each company's discovered product</option>
            {products.filter((p) => p.status !== 'archived').map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
        <Field label="Don't re-send to recent recipients">
          <select value={skipDays} onChange={(event) => setSkipDays(Number(event.target.value))}>
            <option value={7}>Skip if emailed in last 7 days</option>
            <option value={30}>Skip if emailed in last 30 days</option>
            <option value={0}>Always send</option>
          </select>
        </Field>
      </div>
      <Field label="Subject">
        <input required maxLength={500} value={subject} onChange={(event) => { setSubject(event.target.value); setEdited(true); }} />
      </Field>
      <Field label="Message" hint={`Personalised for each company. Placeholders: ${PLACEHOLDER_HELP}`}>
        <textarea required rows={13} maxLength={20000} value={body} onChange={(event) => { setBody(event.target.value); setEdited(true); }} />
      </Field>
      <div className="form-actions">
        <button className="button secondary" type="button" onClick={onClose}>Cancel</button>
        <button className="button primary" type="submit" disabled={send.isPending || !withEmail.length}>
          {send.isPending ? <LoaderCircle className="spin" size={16} aria-hidden="true" /> : <Send size={16} aria-hidden="true" />}
          {send.isPending ? 'Sending…' : `Send to ${withEmail.length} ${withEmail.length === 1 ? 'company' : 'companies'}`}
        </button>
      </div>
    </form>
  );
}
