export type Role = 'admin' | 'analyst' | 'sales' | 'viewer';
export type Country = string;
export interface Session { id: string; email: string; role: Role; csrf_token: string }
export interface ProductInput {
  name: string;
  category: string;
  description: string;
  variety: string;
  finish: string;
  target_countries: string[];
  search_keywords: string[];
  status: 'draft' | 'active' | 'archived';
}
export interface Product extends ProductInput { id: string; created_at: string; updated_at: string }
export interface BuyerInput {
  name: string;
  country: Country;
  website: string | null;
  description: string;
  source_url: string;
  source_excerpt: string;
  buyer_category: string;
  address?: string;
}
export interface Buyer {
  id: string;
  name: string;
  country: Country;
  website: string | null;
  domain: string | null;
  description: string;
  buyer_category: string;
  activity_status: string;
  priority: string;
  quality_score: number;
  verification_state: string;
  address?: string;
  contacts_count?: number;
  matched_products?: string[];
  primary_email?: string | null;
  primary_phone?: string | null;
  created_at: string;
  updated_at: string;
}
export interface ContactInput {
  name: string;
  email?: string | null;
  phone?: string;
  role: string;
  social_url?: string;
  social_platform?: string;
  address?: string;
  source_url: string;
}
export interface Contact extends ContactInput {
  id: string;
  email_status: string;
  phone_status?: string;
  created_at: string;
}
export interface Evidence {
  id: string; kind: string; field: string; value: string;
  source_url: string; excerpt: string; collected_at: string;
}
export interface Match { product_id: string; product_name: string; level: string; confidence: string | number; reasons: string[] }
export interface AISummary { text: string; kind: 'AI_INTERPRETATION'; model: string; created_at: string }
export interface BuyerDetail extends Buyer {
  contacts: Contact[];
  evidence: Evidence[];
  matches: Match[];
  assessment: { priority: string; quality_score: number; reasons: string[]; missing_fields: string[]; outreach_ready: boolean };
  ai_summary: AISummary | null;
}
export interface Job {
  id: string;
  kind: string;
  status: 'queued' | 'running' | 'succeeded' | 'failed';
  url: string | null;
  discovery_run_id?: string | null;
  candidate_id?: string | null;
  payload?: Record<string, unknown>;
  country: Country;
  attempts: number;
  records_processed: number;
  records_successful: number;
  records_failed: number;
  error: string | null;
  buyer_id: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}
export interface JobInput { url: string; country: Country; terms_confirmed: boolean }
export interface DiscoveryRunInput {
  product_id: string;
  countries: Country[];
  max_candidates_per_country: number;
  industries?: string[];
  policy_acknowledged: boolean;
}
export interface DiscoveryProvider {
  name: string;
  enabled: boolean;
  requires_key: false;
  terms_url: string;
  limitations: string;
  worker_status: 'running' | 'offline';
}
export interface DiscoveryRun {
  id: string;
  product_id: string;
  product_name: string;
  countries: Country[];
  keywords: string[];
  industries?: string[];
  queries: { country: Country; query: string; industry?: string }[];
  provider: string;
  status: 'queued' | 'running' | 'completed' | 'partial' | 'failed';
  max_candidates_per_country: number;
  created_at: string;
  counts: {
    candidates: number;
    collected: number;
    rejected: number;
    failed: number;
    duplicates: number;
    searches_done: number;
    searches_total: number;
  };
}
export interface Candidate {
  id: string;
  run_id: string;
  country: Country;
  url: string;
  title: string;
  snippet: string;
  search_query: string;
  search_url: string;
  status: 'queued' | 'collected' | 'rejected' | 'failed' | 'duplicate';
  reason: string;
  buyer_id: string | null;
  created_at: string;
}
export interface RunDetail extends DiscoveryRun {
  candidates: Candidate[];
  jobs: Job[];
}
export interface ProductBreakdown {
  product_id: string;
  product_name: string;
  category: string;
  variety: string;
  buyers_count: number;
  contacts_count: number;
  in_buyers: number;
  gb_buyers: number;
  top_countries?: { country: Country; count: number }[];
}
export interface Dashboard {
  buyers: number; products: number; contacts: number; verified_contacts: number;
  pending_jobs: number; failed_jobs: number; qualified_buyers: number;
  countries: Record<Country, number>;
  priorities: Record<'A' | 'B' | 'C' | 'D', number>;
  products_breakdown?: ProductBreakdown[];
  recent_buyers: Buyer[]; recent_jobs: Job[];
}
export interface Settings {
  groq_enabled: boolean; groq_model: string | null;
  llm_provider?: string; embedding_model?: string | null; embedding_provider?: string | null;
  database: 'sqlite'; outreach_enabled: boolean; version: string;
}
export interface ManagedUser { id: string; email: string; role: Role; active: boolean; created_at: string }
export interface Audit { id: string; action: string; entity_type: string; entity_id: string; created_at: string; actor_id: string }

export interface EmailConfig {
  smtp_host: string;
  smtp_port: number;
  smtp_user: string;
  smtp_from_email: string;
  smtp_from_name: string;
  smtp_use_tls: boolean;
  configured: boolean;
}

export interface EmailLog {
  id: string;
  buyer_id?: string | null;
  contact_id?: string | null;
  recipient_email: string;
  recipient_name: string;
  subject: string;
  body: string;
  sender_email: string;
  status: 'sent' | 'failed';
  error_message?: string | null;
  actor_id?: string | null;
  created_at: string;
}

export interface EmailTemplateResponse {
  subject: string;
  body: string;
  recipient_email: string;
  recipient_name: string;
  buyer_id?: string | null;
  buyer_name?: string | null;
  contact_id?: string | null;
  product_id?: string | null;
  product_name?: string | null;
}

export interface SendEmailPayload {
  recipient_email: string;
  recipient_name?: string;
  subject: string;
  body: string;
  buyer_id?: string | null;
  contact_id?: string | null;
}

export interface SendEmailResult {
  success: boolean;
  message: string;
  log: EmailLog;
}
export interface BulkTemplate { subject: string; body: string; product_id: string | null; placeholders: string[] }
export interface BulkEmailPayload {
  buyer_ids: string[];
  subject: string;
  body: string;
  product_id?: string | null;
  skip_recent_days?: number;
}
export interface BulkEmailResultRow {
  buyer_id: string;
  buyer_name: string;
  recipient_email: string | null;
  status: 'sent' | 'failed' | 'skipped';
  message: string;
  log_id?: string;
}
export interface BulkEmailResult { sent: number; failed: number; skipped: number; results: BulkEmailResultRow[] }

export type DemandLevel = 'High' | 'Medium' | 'Low' | 'Not scanned' | 'Scanning' | 'Search unavailable';
export interface DemandMetrics {
  score: number | null;
  level: DemandLevel;
  confidence: 'low' | 'medium' | 'high';
  searches: number;
  searches_failed: number;
  searches_pending: number;
  search_results: number;
  candidates: number;
  pages_checked: number;
  relevant_companies: number;
  demand_signals: number;
  buyers: number;
  buyers_with_email: number;
  buyers_with_phone: number;
}
export interface DemandCountryRow extends DemandMetrics { country: Country; label: string }
export interface DemandIndustryRow extends DemandMetrics { industry: string; label: string }
export interface DemandCell extends DemandMetrics { country: Country; industry: string }
export interface DemandSignalExample {
  country: Country; industry: string; signal: string; title: string; snippet: string; url: string; buyer_id: string | null;
}
export interface DemandReport {
  product_id: string;
  product_name: string;
  category: string;
  generated_at: string;
  method: string;
  runs: number;
  summary: DemandMetrics;
  top_market: DemandCountryRow | null;
  top_industry: DemandIndustryRow | null;
  by_country: DemandCountryRow[];
  by_industry: DemandIndustryRow[];
  matrix: DemandCell[];
  signal_examples: DemandSignalExample[];
}
export interface DemandOverviewRow extends DemandMetrics {
  product_id: string;
  product_name: string;
  category: string;
  status: string;
  runs: number;
  top_market: string | null;
  top_industry: string | null;
}
