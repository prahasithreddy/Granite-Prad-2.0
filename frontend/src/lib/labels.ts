// Plain-language translations of internal/backend status codes for non-technical users.
// Keep all "what does this mean for me" wording here so every screen stays consistent.

export function fitLabel(priority: string): string {
  switch (priority) {
    case 'A': return 'Strong match';
    case 'B': return 'Good match';
    case 'C': return 'Possible match';
    default: return 'Needs more info';
  }
}

export function fitTone(priority: string): 'good' | 'amber' | 'neutral' {
  if (priority === 'A' || priority === 'B') return 'good';
  if (priority === 'C') return 'amber';
  return 'neutral';
}

export function emailStatusLabel(status: string): string {
  switch (status) {
    case 'Verified': return 'Confirmed working';
    case 'Invalid': return 'Invalid address';
    case 'Risky': return 'Risky / unreliable';
    case 'Catch-all': return 'Unconfirmed (shared inbox)';
    default: return 'Not checked yet';
  }
}

export function emailStatusTone(status: string): 'good' | 'amber' | 'bad' | 'neutral' {
  switch (status) {
    case 'Verified': return 'good';
    case 'Invalid': return 'bad';
    case 'Risky':
    case 'Catch-all': return 'amber';
    default: return 'neutral';
  }
}

export function readinessLabel(missingCount: number, priority: string): string {
  if (priority !== 'D' && missingCount === 0) return 'Ready to review for outreach';
  if (missingCount > 2) return 'Needs more information';
  return 'Needs a quick review';
}

export function candidateStageLabel(status: string): string {
  switch (status) {
    case 'collected': return 'Added to your buyers';
    case 'queued': return 'Checking website…';
    case 'rejected': return 'Not a match';
    case 'duplicate': return 'Already have this company';
    case 'failed': return "Couldn't load this site";
    default: return status;
  }
}

export function candidateStageTone(status: string): 'good' | 'amber' | 'bad' | 'neutral' {
  switch (status) {
    case 'collected': return 'good';
    case 'queued': return 'amber';
    case 'rejected':
    case 'duplicate': return 'neutral';
    case 'failed': return 'bad';
    default: return 'neutral';
  }
}

export function jobStageLabel(status: string): string {
  switch (status) {
    case 'succeeded': return 'Done';
    case 'running': return 'Working…';
    case 'queued': return 'Waiting';
    case 'failed': return 'Error';
    default: return status;
  }
}

// Maps common backend error text to a short, non-technical explanation.
export function friendlyJobError(message: string | null): string {
  if (!message) return '';
  const lower = message.toLowerCase();
  if (lower.includes('challenge') || lower.includes('202')) return "This website blocked automatic checking.";
  if (lower.includes('robots')) return "This website doesn't allow automatic checking.";
  if (lower.includes('timeout') || lower.includes('timed out')) return 'The website took too long to respond.';
  if (lower.includes('lease expired') || lower.includes('interrupted')) return 'Interrupted; it will be retried automatically.';
  if (lower.includes('insufficient source text') || lower.includes('keyword')) return "The page didn't have enough relevant information.";
  return "This website couldn't be checked automatically.";
}
