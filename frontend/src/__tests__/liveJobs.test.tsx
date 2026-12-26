import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { ApiRequestError } from '../api/client';
import { Sidebar } from '../components/layout/Sidebar';
import { LiveJobs } from '../pages/LiveJobs';
import type { LiveJobsResponse } from '../types/api';

vi.mock('../api/liveJobs', () => ({
  searchLiveJobs: vi.fn(),
}));

import * as liveJobsApi from '../api/liveJobs';

const MOCK_LIVE_RESPONSE: LiveJobsResponse = {
  provider: 'jooble_india',
  source_attribution: 'Live listings provided by Jooble India (in.jooble.org).',
  country: 'India',
  keyword: 'Python Developer',
  location: 'Bengaluru, India',
  page: 1,
  limit: 10,
  total_count: 15,
  returned_count: 1,
  cached: false,
  is_external_live_data: true,
  jobs: [
    {
      id: '9001',
      title: 'Senior Python Developer',
      company_name: 'Acme India Pvt Ltd',
      location: 'Bengaluru, Karnataka',
      salary: '₹15,00,000 - ₹20,00,000',
      employment_type: 'Full-time',
      description: 'Build FastAPI services with PostgreSQL.',
      posted_at: '2026-12-20T09:00:00Z',
      source: 'example.in (via Jooble India)',
      provider: 'jooble_india',
      apply_url: 'https://in.jooble.org/desc/9001',
      is_external: true,
    },
  ],
};

function renderLiveJobs() {
  return render(
    <MemoryRouter initialEntries={['/live-jobs']}>
      <LiveJobs />
    </MemoryRouter>,
  );
}

describe('LiveJobs Page & Sidebar', () => {
  it('includes Live Jobs link in sidebar navigation', () => {
    render(
      <MemoryRouter>
        <Sidebar open={true} onClose={vi.fn()} />
      </MemoryRouter>,
    );
    expect(screen.getByRole('link', { name: 'Live Jobs' })).toHaveAttribute('href', '/live-jobs');
  });

  it('renders initial search form and searches live jobs with Apply Now link', async () => {
    const user = userEvent.setup();
    vi.mocked(liveJobsApi.searchLiveJobs).mockResolvedValue(MOCK_LIVE_RESPONSE);

    renderLiveJobs();
    expect(screen.getByText('Search Live Job Opportunities in India')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Search/i }));

    await waitFor(() => {
      expect(liveJobsApi.searchLiveJobs).toHaveBeenCalledWith({
        keyword: 'Python Developer',
        location: 'Bengaluru',
        page: 1,
        limit: 10,
      });
    });

    expect(await screen.findByText('Senior Python Developer')).toBeInTheDocument();
    expect(screen.getByText('Acme India Pvt Ltd')).toBeInTheDocument();
    expect(screen.getByText('₹15,00,000 - ₹20,00,000')).toBeInTheDocument();
    expect(screen.getByText('Full-time')).toBeInTheDocument();
    expect(screen.getByText('Live External')).toBeInTheDocument();

    const applyLink = screen.getByRole('link', { name: /Apply Now/i });
    expect(applyLink).toHaveAttribute('href', 'https://in.jooble.org/desc/9001');
    expect(applyLink).toHaveAttribute('target', '_blank');
    expect(applyLink).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it('shows empty state when Jooble returns zero jobs', async () => {
    const user = userEvent.setup();
    vi.mocked(liveJobsApi.searchLiveJobs).mockResolvedValue({
      ...MOCK_LIVE_RESPONSE,
      total_count: 0,
      returned_count: 0,
      jobs: [],
    });

    renderLiveJobs();
    await user.click(screen.getByRole('button', { name: /Search/i }));
    expect(await screen.findByText('No Live Jobs Found')).toBeInTheDocument();
  });

  it('shows loading state while searching', async () => {
    const user = userEvent.setup();
    let resolvePromise!: (value: LiveJobsResponse) => void;
    vi.mocked(liveJobsApi.searchLiveJobs).mockImplementation(
      () =>
        new Promise<LiveJobsResponse>((resolve) => {
          resolvePromise = resolve;
        }),
    );

    renderLiveJobs();
    await user.click(screen.getByRole('button', { name: /Search/i }));
    expect(screen.getByText(/Searching live job openings across India/i)).toBeInTheDocument();

    resolvePromise(MOCK_LIVE_RESPONSE);
    expect(await screen.findByText('Senior Python Developer')).toBeInTheDocument();
  });

  it('shows clear rate-limit and unavailable error states', async () => {
    const user = userEvent.setup();
    vi.mocked(liveJobsApi.searchLiveJobs).mockRejectedValueOnce(
      new ApiRequestError('Jooble India API rate limit reached.', 429),
    );

    renderLiveJobs();
    await user.click(screen.getByRole('button', { name: /Search/i }));
    expect(await screen.findByText('Rate Limit Reached')).toBeInTheDocument();
    expect(screen.getByText('Jooble India API rate limit reached.')).toBeInTheDocument();

    vi.mocked(liveJobsApi.searchLiveJobs).mockRejectedValueOnce(
      new ApiRequestError('Live job search is not configured on the server.', 503),
    );
    await user.click(screen.getByRole('button', { name: /Search/i }));
    expect(await screen.findByText('Live Jobs Unavailable')).toBeInTheDocument();
  });
});
