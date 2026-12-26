import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiRequestError } from '../api/client';
import * as liveRecApi from '../api/liveRecommendations';
import * as resumesApi from '../api/resumes';
import { Sidebar } from '../components/layout/Sidebar';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { LiveRecommendations } from '../pages/LiveRecommendations';
import type { LiveJobRecommendationsResponse, ResumeSummaryItem } from '../types/api';

const SAMPLE_RESUMES: ResumeSummaryItem[] = [
  {
    resume_id: 5,
    filename: 'safe-uuid-5.pdf',
    skill_count: 6,
    has_embedding: true,
    created_at: '2026-12-23T10:00:00Z',
  },
];

const SAMPLE_RESPONSE: LiveJobRecommendationsResponse = {
  resume_id: 5,
  resume_embedding_source: 'stored',
  provider: 'jooble_india',
  source_attribution: 'Live listings provided by Jooble India (in.jooble.org).',
  country: 'India',
  keyword: 'Python Developer',
  location: 'Bengaluru, India',
  page: 1,
  limit: 20,
  top_k: 10,
  total_count: 100,
  total_jobs_fetched: 20,
  skipped_malformed_count: 0,
  returned_count: 1,
  cached_provider_response: false,
  is_external_live_data: true,
  embedding_model: 'sentence-transformers/all-MiniLM-L6-v2',
  embedding_dimension: 384,
  score_type: 'semantic_similarity',
  score_note: 'Match scores represent cosine-based semantic similarity (0-100). Not hiring probability.',
  gemini_configured: false,
  ai_explanation_requested: false,
  processing_time_ms: 420.5,
  recommendations: [
    {
      job_id: 'ext-101',
      title: 'Backend Python Engineer',
      company_name: 'Acme India',
      location: 'Bengaluru',
      salary: '₹15,00,000 - ₹20,00,000',
      employment_type: 'Full-time',
      description: 'Build FastAPI APIs with Python, PostgreSQL, and Docker.',
      description_quality: 'sufficient',
      posted_at: '2026-12-20T09:00:00Z',
      match_score: 84.5,
      score_type: 'semantic_similarity',
      match_note: 'High semantic similarity between the resume and the job description and requirements.',
      extracted_job_skills: ['Docker', 'FastAPI', 'PostgreSQL', 'Python'],
      matching_skills: ['FastAPI', 'PostgreSQL', 'Python'],
      missing_skills: ['Docker'],
      skill_coverage_percentage: 75.0,
      skill_gap_note: 'Missing skills listed here were not detected in the uploaded resume.',
      ai_explanation: null,
      learning_priorities: [],
      explanation_status: 'skipped',
      explanation_error: null,
      apply_url: 'https://in.jooble.org/jdp/101',
      source: 'hirist.com (via Jooble India)',
      provider: 'jooble_india',
      is_external: true,
    },
  ],
};

function renderPage() {
  return render(
    <WorkspaceProvider>
      <MemoryRouter>
        <LiveRecommendations />
      </MemoryRouter>
    </WorkspaceProvider>,
  );
}

describe('LiveRecommendations Page & Navigation', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it('includes Live Matches link in sidebar navigation', () => {
    render(
      <MemoryRouter>
        <Sidebar open={true} onClose={vi.fn()} />
      </MemoryRouter>,
    );
    const link = screen.getByRole('link', { name: /Live Matches/i });
    expect(link).toHaveAttribute('href', '/live-recommendations');
  });

  it('selects resume, fetches recommendations, displays scores, skills, and safe apply link', async () => {
    vi.spyOn(resumesApi, 'listUploadedResumes').mockResolvedValue(SAMPLE_RESUMES);
    const spy = vi
      .spyOn(liveRecApi, 'fetchLiveRecommendations')
      .mockResolvedValueOnce(SAMPLE_RESPONSE);

    renderPage();

    await waitFor(() => {
      expect(screen.getByRole('option', { name: /#5 — safe-uuid-5\.pdf/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Get Live Recommendations/i }));

    await waitFor(() => {
      expect(screen.getByText('Backend Python Engineer')).toBeInTheDocument();
    });

    expect(spy).toHaveBeenCalledWith(
      expect.objectContaining({
        resume_id: 5,
        keyword: 'Python Developer',
        location: 'Bengaluru',
      }),
    );
    expect(screen.getByText('84.50% Match')).toBeInTheDocument();
    expect(screen.getByText('75.00%')).toBeInTheDocument();
    expect(screen.getByText('Docker')).toBeInTheDocument();
    expect(screen.getByText('FastAPI')).toBeInTheDocument();

    const applyLink = screen.getByRole('link', { name: /Apply Now/i });
    expect(applyLink).toHaveAttribute('href', 'https://in.jooble.org/jdp/101');
    expect(applyLink).toHaveAttribute('target', '_blank');
    expect(applyLink.getAttribute('rel')).toContain('noopener');
  });

  it('truncates long UUID resume filenames visually while keeping full name in tooltip', async () => {
    const longFilename = '1e2afcc97874456d872455ba61dde5fd.pdf';
    vi.spyOn(resumesApi, 'listUploadedResumes').mockResolvedValue([
      {
        resume_id: 9,
        filename: longFilename,
        skill_count: 12,
        has_embedding: true,
        created_at: '2026-12-23T10:00:00Z',
      },
    ]);

    renderPage();

    const opt = await screen.findByRole('option', { name: /#9 — 1e2afcc9\.\.\.dde5fd\.pdf/i });
    expect(opt.getAttribute('title')).toContain(longFilename);
    const select = screen.getByLabelText(/Select Uploaded Resume/i);
    expect(select.className).toContain('truncate');
  });

  it('shows empty state when no matching live listings are returned', async () => {
    vi.spyOn(resumesApi, 'listUploadedResumes').mockResolvedValue(SAMPLE_RESUMES);
    vi.spyOn(liveRecApi, 'fetchLiveRecommendations').mockResolvedValueOnce({
      ...SAMPLE_RESPONSE,
      total_count: 0,
      total_jobs_fetched: 0,
      returned_count: 0,
      recommendations: [],
    });

    renderPage();
    await waitFor(() => {
      expect(screen.getByRole('option', { name: /#5/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Get Live Recommendations/i }));
    await waitFor(() => {
      expect(screen.getByText(/No Matching Live Listings Found/i)).toBeInTheDocument();
    });
  });

  it('shows loading state while matching is in flight', async () => {
    vi.spyOn(resumesApi, 'listUploadedResumes').mockResolvedValue(SAMPLE_RESUMES);
    let resolveFn!: (v: LiveJobRecommendationsResponse) => void;
    vi.spyOn(liveRecApi, 'fetchLiveRecommendations').mockReturnValueOnce(
      new Promise<LiveJobRecommendationsResponse>((resolve) => {
        resolveFn = resolve;
      }),
    );

    renderPage();
    await waitFor(() => {
      expect(screen.getByRole('option', { name: /#5/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Get Live Recommendations/i }));
    expect(screen.getByText(/Finding your best live job matches/i)).toBeInTheDocument();

    resolveFn(SAMPLE_RESPONSE);
    await waitFor(() => {
      expect(screen.getByText('Backend Python Engineer')).toBeInTheDocument();
    });
  });

  it('shows resume-not-selected guidance when no resumes exist and surfaces API errors cleanly', async () => {
    vi.spyOn(resumesApi, 'listUploadedResumes').mockResolvedValue([]);
    renderPage();

    await waitFor(() => {
      expect(screen.getByText(/No Resume Selected/i)).toBeInTheDocument();
    });

    vi.spyOn(liveRecApi, 'fetchLiveRecommendations').mockRejectedValueOnce(
      new ApiRequestError('Jooble India API is temporarily unavailable.', 503),
    );
    fireEvent.change(screen.getByLabelText(/Select Uploaded Resume/i), { target: { value: '5' } });
    fireEvent.click(screen.getByRole('button', { name: /Get Live Recommendations/i }));

    await waitFor(() => {
      expect(screen.getByText(/Live Matching Unavailable/i)).toBeInTheDocument();
    });
  });
});
