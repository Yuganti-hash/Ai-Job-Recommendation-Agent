import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AnalysisCard } from '../components/analysis/AnalysisCard';
import { RecommendationCard } from '../components/jobs/RecommendationCard';
import { Sidebar } from '../components/layout/Sidebar';
import { WorkspaceProvider } from '../context/WorkspaceContext';
import { useWorkspace } from '../hooks/useWorkspace';
import { Dashboard } from '../pages/Dashboard';
import { Recommendations } from '../pages/Recommendations';
import { SkillGapAnalysis } from '../pages/SkillGapAnalysis';
import { UploadResume } from '../pages/UploadResume';
import type {
  AIAnalysisResponse,
  JobAIAnalysisResponse,
  RecommendationResponse,
  ResumeUploadResponse,
} from '../types/api';

vi.mock('../api/health', () => ({
  fetchApiStatus: vi.fn(),
  fetchDatabaseHealth: vi.fn(),
  fetchEmbeddingStatus: vi.fn(),
  triggerResumeEmbeddings: vi.fn(),
  triggerJobEmbeddings: vi.fn(),
}));

vi.mock('../api/jobs', () => ({
  listJobs: vi.fn(),
  fetchJobById: vi.fn(),
}));

vi.mock('../api/resume', () => ({
  uploadResume: vi.fn(),
}));

vi.mock('../api/recommendations', () => ({
  fetchRecommendations: vi.fn(),
  fetchRecommendationsByResumeId: vi.fn(),
}));

vi.mock('../api/analysis', () => ({
  runAIAnalysis: vi.fn(),
}));

import * as analysisApi from '../api/analysis';
import * as healthApi from '../api/health';
import * as jobsApi from '../api/jobs';
import * as recApi from '../api/recommendations';
import * as resumeApi from '../api/resume';

const MOCK_UPLOAD_RESULT: ResumeUploadResponse = {
  resume_id: 42,
  candidate_id: 7,
  filename: 'abcdef0123456789abcdef0123456789.pdf',
  extracted_skills: {
    technical_skills: ['Docker', 'FastAPI', 'PostgreSQL', 'Python'],
    programming_languages: ['Python'],
    frameworks: ['FastAPI'],
    databases: ['PostgreSQL'],
    tools: ['Docker'],
  },
  education: ['B.S. CS'],
  experience: ['Backend Engineer'],
  projects: [],
  processing_status: 'processed',
};

const MOCK_RECOMMENDATIONS: RecommendationResponse = {
  resume_id: 42,
  total_recommendations: 1,
  requested_top_k: 10,
  applied_filters: {
    location: null,
    experience_level: null,
    job_type: null,
    company_name: null,
  },
  recommendations: [
    {
      job_id: 101,
      title: 'Senior Python Backend Engineer',
      company_name: 'Kestrel AI',
      location: 'Bengaluru, India',
      description: 'Build FastAPI and PostgreSQL microservices.',
      required_skills: ['Python', 'FastAPI', 'PostgreSQL', 'Kubernetes'],
      experience_level: 'Senior',
      job_type: 'Remote',
      source_url: 'https://synthetic.example.com/jobs/101',
      similarity_score: 76.79,
      explanation: 'High semantic similarity between the resume and the job description.',
    },
  ],
  score_note: 'similarity_score is a semantic cosine-similarity percentage (0–100), not a hiring probability.',
  metrics: {
    total_query_time_ms: 12.5,
    db_query_time_ms: 5.2,
    candidate_jobs_considered: 550,
    results_returned: 1,
  },
};

function renderWithProviders(ui: React.ReactElement, initialEntries = ['/']) {
  return render(
    <WorkspaceProvider>
      <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
    </WorkspaceProvider>,
  );
}

describe('Sidebar Navigation', () => {
  it('renders all 5 required navigation links', () => {
    renderWithProviders(<Sidebar open={true} onClose={vi.fn()} />);
    expect(screen.getByRole('link', { name: 'Dashboard' })).toHaveAttribute('href', '/');
    expect(screen.getByRole('link', { name: 'Upload Resume' })).toHaveAttribute('href', '/upload');
    expect(screen.getByRole('link', { name: 'Job Recommendations' })).toHaveAttribute(
      'href',
      '/recommendations',
    );
    expect(screen.getByRole('link', { name: 'Skill Gap Analysis' })).toHaveAttribute(
      'href',
      '/skill-gap',
    );
    expect(screen.getByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings');
  });
});

describe('Dashboard', () => {
  it('shows honest empty state and live API counts', async () => {
    vi.mocked(jobsApi.listJobs).mockResolvedValue({
      items: [],
      total: 550,
      page: 1,
      page_size: 1,
      total_pages: 550,
    });
    vi.mocked(healthApi.fetchApiStatus).mockResolvedValue({
      status: 'operational',
      application: 'AI Job Recommendation Agent',
      api_version: '0.1.0',
      environment: 'development',
      database_configured: true,
    });
    vi.mocked(healthApi.fetchDatabaseHealth).mockResolvedValue({
      status: 'connected',
      database: 'PostgreSQL',
      pgvector: 'available',
    });
    vi.mocked(healthApi.fetchEmbeddingStatus).mockResolvedValue({
      model_name: 'sentence-transformers/all-MiniLM-L6-v2',
      embedding_dimension: 384,
      device: 'cpu',
      normalized: true,
      model_loaded: false,
      model_load_time_seconds: null,
      total_jobs: 550,
      jobs_with_embeddings: 550,
      jobs_without_embeddings: 0,
      total_resumes: 0,
      resumes_with_embeddings: 0,
      resumes_without_embeddings: 0,
    });

    renderWithProviders(<Dashboard />);
    expect(await screen.findByText('550')).toBeInTheDocument();
    expect(screen.getByText('Not Uploaded')).toBeInTheDocument();
    expect(screen.getAllByText('No Run Yet').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Connected')).toBeInTheDocument();
  });

  it('shows error banner when backend is completely unreachable', async () => {
    vi.mocked(jobsApi.listJobs).mockRejectedValue(new Error('Network down'));
    vi.mocked(healthApi.fetchApiStatus).mockRejectedValue(new Error('Network down'));
    vi.mocked(healthApi.fetchDatabaseHealth).mockRejectedValue(new Error('Network down'));
    vi.mocked(healthApi.fetchEmbeddingStatus).mockRejectedValue(new Error('Network down'));

    renderWithProviders(<Dashboard />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Network down');
  });
});

describe('UploadResume', () => {
  it('validates PDF-only extension and 5 MB limit', async () => {
    renderWithProviders(<UploadResume />, ['/upload']);
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;

    // Non-PDF file rejected
    const txtFile = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    fireEvent.change(input, { target: { files: [txtFile] } });
    expect(await screen.findByText(/Only PDF files/i)).toBeInTheDocument();

    // Oversized PDF (> 5 MB) rejected
    const bigPdf = new File([new Uint8Array(5 * 1024 * 1024 + 100)], 'huge.pdf', {
      type: 'application/pdf',
    });
    fireEvent.change(input, { target: { files: [bigPdf] } });
    expect(await screen.findByText(/5 MB maximum/i)).toBeInTheDocument();
  });

  it('validates candidate fields, uploads PDF, displays extracted skills, and stores no PII in localStorage', async () => {
    const user = userEvent.setup();
    vi.mocked(resumeApi.uploadResume).mockResolvedValue(MOCK_UPLOAD_RESULT);
    vi.mocked(healthApi.triggerResumeEmbeddings).mockResolvedValue({
      total_records_considered: 1,
      successful_embeddings: 1,
      skipped_records: 0,
      failed_records: 0,
      processing_duration_seconds: 0.1,
      avg_processing_time_ms: 100,
      records_per_second: 10,
      model_name: 'sentence-transformers/all-MiniLM-L6-v2',
      embedding_dimension: 384,
      device: 'cpu',
      batch_size: 32,
      normalized: true,
      model_load_time_seconds: 4.0,
    });

    renderWithProviders(<UploadResume />, ['/upload']);

    // Empty fields trigger validation
    await user.click(screen.getByRole('button', { name: /Upload & Extract Skills/i }));
    expect(await screen.findByText('Candidate full name is required.')).toBeInTheDocument();
    expect(screen.getByText('Candidate email is required.')).toBeInTheDocument();

    // Fill valid candidate details and upload PDF
    await user.type(screen.getByLabelText(/Candidate Full Name/i), 'Jane Private');
    await user.type(screen.getByLabelText(/Candidate Email/i), 'jane.private@example.com');
    const pdfFile = new File(['%PDF-1.7 test'], 'resume.pdf', { type: 'application/pdf' });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [pdfFile] } });

    await user.click(screen.getByRole('button', { name: /Upload & Extract Skills/i }));

    expect(await screen.findByText('Resume Processed Successfully')).toBeInTheDocument();
    expect(screen.getByText('FastAPI')).toBeInTheDocument();
    expect(screen.getByText('PostgreSQL')).toBeInTheDocument();

    // Privacy check: ONLY non-sensitive metadata in localStorage!
    expect(window.localStorage.getItem('careerlens_active_resume_id')).toBe('42');
    const serialized = JSON.stringify(window.localStorage);
    expect(serialized).not.toContain('jane.private@example.com');
    expect(serialized).not.toContain('Jane Private');
  });

  it('displays API error banner on upload failure', async () => {
    const user = userEvent.setup();
    vi.mocked(resumeApi.uploadResume).mockRejectedValue(new Error('Corrupted PDF document'));

    renderWithProviders(<UploadResume />, ['/upload']);
    await user.type(screen.getByLabelText(/Candidate Full Name/i), 'Test User');
    await user.type(screen.getByLabelText(/Candidate Email/i), 'test@example.com');
    const pdfFile = new File(['%PDF-1.7 broken'], 'broken.pdf', { type: 'application/pdf' });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [pdfFile] } });

    await user.click(screen.getByRole('button', { name: /Upload & Extract Skills/i }));
    expect(await screen.findByText('Corrupted PDF document')).toBeInTheDocument();
  });
});

describe('WorkspaceContext Persistence', () => {
  it('restores resume ID from localStorage and clears cleanly', async () => {
    window.localStorage.setItem('careerlens_active_resume_id', '99');

    function Consumer() {
      const { activeResumeId, clearWorkspace } = useWorkspace();
      return (
        <div>
          <span data-testid="rid">{activeResumeId ?? 'none'}</span>
          <button onClick={clearWorkspace}>Clear</button>
        </div>
      );
    }

    const user = userEvent.setup();
    renderWithProviders(<Consumer />);
    expect(screen.getByTestId('rid')).toHaveTextContent('99');
    await user.click(screen.getByRole('button', { name: 'Clear' }));
    expect(screen.getByTestId('rid')).toHaveTextContent('none');
    expect(window.localStorage.getItem('careerlens_active_resume_id')).toBeNull();
  });
});

describe('Recommendations Page & Card', () => {
  it('guides user to upload when no resume is active', () => {
    renderWithProviders(<Recommendations />, ['/recommendations']);
    expect(screen.getByText('No Resume Uploaded Yet')).toBeInTheDocument();
  });

  it('renders exact backend similarity score and filters', async () => {
    const user = userEvent.setup();
    window.localStorage.setItem('careerlens_active_resume_id', '42');
    vi.mocked(recApi.fetchRecommendations).mockResolvedValue(MOCK_RECOMMENDATIONS);

    renderWithProviders(<Recommendations />, ['/recommendations']);
    expect(await screen.findByText('Senior Python Backend Engineer')).toBeInTheDocument();
    expect(screen.getByText('76.79% match')).toBeInTheDocument();

    await user.type(screen.getByLabelText('Location'), 'Bengaluru');
    await user.click(screen.getByRole('button', { name: 'Apply Filters' }));

    await waitFor(() => {
      expect(recApi.fetchRecommendations).toHaveBeenLastCalledWith(
        expect.objectContaining({
          resume_id: 42,
          location: 'Bengaluru',
        }),
      );
    });
  });

  it('renders empty state when backend returns 0 matching jobs', async () => {
    window.localStorage.setItem('careerlens_active_resume_id', '42');
    vi.mocked(recApi.fetchRecommendations).mockResolvedValue({
      ...MOCK_RECOMMENDATIONS,
      total_recommendations: 0,
      recommendations: [],
    });

    renderWithProviders(<Recommendations />, ['/recommendations']);
    expect(await screen.findByText('No Matching Jobs Found')).toBeInTheDocument();
  });

  it('renders RecommendationCard cleanly', () => {
    render(<RecommendationCard job={MOCK_RECOMMENDATIONS.recommendations[0]} rank={1} />);
    expect(screen.getByText('Kestrel AI')).toBeInTheDocument();
    expect(screen.getByText('76.79% match')).toBeInTheDocument();
  });
});

describe('SkillGapAnalysis Page & Card', () => {
  const baseJobItem: JobAIAnalysisResponse = {
    job_id: 101,
    title: 'Senior Python Backend Engineer',
    company_name: 'Kestrel AI',
    location: 'Bengaluru, India',
    semantic_similarity_score: 76.79,
    matched_skills: ['FastAPI', 'PostgreSQL', 'Python'],
    missing_skills: ['Kubernetes'],
    skill_coverage_percentage: 75.0,
    skill_gap_note: 'Missing skills listed here were not detected in the uploaded resume.',
    ai_explanation: null,
    learning_priorities: [],
    explanation_status: 'unavailable_not_configured',
    explanation_error: 'GEMINI_API_KEY is not configured.',
  };

  it('renders skill_gap_only state honestly with zero fabricated AI text', async () => {
    window.localStorage.setItem('careerlens_active_resume_id', '42');
    const mockRes: AIAnalysisResponse = {
      resume_id: 42,
      analysis_status: 'skill_gap_only',
      total_jobs_analyzed: 1,
      requested_top_k: 5,
      applied_filters: {
        location: null,
        experience_level: null,
        job_type: null,
        company_name: null,
      },
      gemini_model: 'gemini-2.5-flash',
      gemini_configured: false,
      generated_at: '2026-12-23T12:00:00Z',
      processing_time_ms: 14.2,
      results: [baseJobItem],
      score_note: 'Neither metric guarantees hiring.',
    };
    vi.mocked(analysisApi.runAIAnalysis).mockResolvedValue(mockRes);

    renderWithProviders(<SkillGapAnalysis />, ['/skill-gap']);
    expect(await screen.findByText('Skill Breakdown Only')).toBeInTheDocument();
    expect(screen.getByText(/Skill Coverage: 75.00%/i)).toBeInTheDocument();
    expect(screen.getByText(/Alignment: 76.79%/i)).toBeInTheDocument();
    expect(screen.getByText(/AI career insights are currently unavailable/i)).toBeInTheDocument();
    expect(screen.getByText('Kubernetes')).toBeInTheDocument();
    expect(screen.getByText('AI Insights Off')).toBeInTheDocument();
  });

  it('renders completed Gemini explanation and learning priorities', () => {
    const completedItem: JobAIAnalysisResponse = {
      ...baseJobItem,
      explanation_status: 'available',
      explanation_error: null,
      ai_explanation: {
        match_summary: 'Strong overlap with FastAPI and PostgreSQL requirements.',
        strengths: ['Python', 'FastAPI'],
        skill_gap_summary: 'Kubernetes was not detected in the uploaded resume.',
        learning_priorities: ['Learn Kubernetes deployments', 'Practice Helm basics'],
        readiness_recommendation: 'Highlight container orchestration projects.',
      },
      learning_priorities: ['Learn Kubernetes deployments', 'Practice Helm basics'],
    };

    render(<AnalysisCard item={completedItem} />);
    expect(screen.getByText('AI Insights Ready')).toBeInTheDocument();
    expect(
      screen.getByText('Strong overlap with FastAPI and PostgreSQL requirements.'),
    ).toBeInTheDocument();
    expect(screen.getByText('Learn Kubernetes deployments')).toBeInTheDocument();
  });

  it('shows error banner when AI analysis API fails', async () => {
    window.localStorage.setItem('careerlens_active_resume_id', '42');
    vi.mocked(analysisApi.runAIAnalysis).mockRejectedValue(new Error('Backend analysis failed'));

    renderWithProviders(<SkillGapAnalysis />, ['/skill-gap']);
    expect(await screen.findByText('Backend analysis failed')).toBeInTheDocument();
  });
});
