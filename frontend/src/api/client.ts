import axios, { AxiosError } from 'axios';
import type { ApiErrorDetail } from '../types/api';

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const API_BASE_URL =
  rawBaseUrl && rawBaseUrl.length > 0
    ? rawBaseUrl.replace(/\/+$/, '')
    : 'http://localhost:8000';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: {
    Accept: 'application/json',
  },
});

export class ApiRequestError extends Error {
  statusCode: number | null;

  constructor(message: string, statusCode: number | null = null) {
    super(message);
    this.name = 'ApiRequestError';
    this.statusCode = statusCode;
  }
}

export function extractApiErrorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    return error.message;
  }
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<{
      detail?: string | ApiErrorDetail[];
      error?: string;
      message?: string;
    }>;
    if (!axiosError.response) {
      return 'Unable to reach CareerLens right now. Please confirm the local service is running and try again.';
    }
    const { data, status } = axiosError.response;
    if (typeof data?.detail === 'string' && data.detail.trim()) {
      return data.detail;
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      const first = data.detail[0];
      const field = first.loc ? first.loc.filter((part) => part !== 'body').join('.') : '';
      return field && first.msg
        ? `${field}: ${first.msg}`
        : first.msg || `Request validation failed (HTTP ${status}).`;
    }
    if (typeof data?.error === 'string' && data.error.trim()) {
      return `${data.error} (HTTP ${status}).`;
    }
    return `API request failed with HTTP ${status}.`;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return 'An unexpected error occurred while communicating with the API.';
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    const statusCode = axios.isAxiosError(error) ? error.response?.status ?? null : null;
    return Promise.reject(new ApiRequestError(extractApiErrorMessage(error), statusCode));
  },
);
