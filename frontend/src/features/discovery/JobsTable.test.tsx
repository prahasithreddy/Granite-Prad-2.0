import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { JobsTable } from './JobsTable';
import type { Job } from '../../types';
import { searchJob } from '../../test/discoveryFixtures';

describe('discovery outcomes', () => {
  it('renders a search payload with no URL and distinguishes search success from verification', () => {
    render(<MemoryRouter><JobsTable jobs={[searchJob]} /></MemoryRouter>);
    expect(screen.getByText('granite slabs UK companies')).toBeInTheDocument();
    expect(screen.getByText('Search finished')).toBeInTheDocument();
    expect(screen.queryByText('No valid source URL')).not.toBeInTheDocument();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });

  it.each([undefined, {}, { query: 42 }, { query: ' ' }])('handles an absent or non-string search query: %j', (payload) => {
    render(<MemoryRouter><JobsTable jobs={[{ ...searchJob, payload }]} /></MemoryRouter>);
    expect(screen.getByText('Searching for matching companies')).toBeInTheDocument();
    expect(screen.queryByText('No valid source URL')).not.toBeInTheDocument();
  });

  it('shows a friendly error, technical details on request, and linked buyers', async () => {
    const job: Job = {
      id: 'job-test', kind: 'website', status: 'failed', url: 'https://source.example.test', country: 'GB',
      attempts: 2, records_processed: 3, records_successful: 1, records_failed: 2,
      error: 'Source blocked collection', buyer_id: 'buyer-test',
      created_at: '2026-01-01T00:00:00Z', started_at: null, finished_at: null,
    };
    render(<MemoryRouter><JobsTable jobs={[job]} /></MemoryRouter>);
    expect(screen.getByText("This website couldn't be checked automatically.")).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View buyer' })).toHaveAttribute('href', '/buyers/buyer-test');
    await userEvent.setup().click(screen.getByText('Show technical details'));
    expect(screen.getByText('Source blocked collection')).toBeInTheDocument();
    expect(screen.getByText(/2 attempts/)).toBeInTheDocument();
  });
});