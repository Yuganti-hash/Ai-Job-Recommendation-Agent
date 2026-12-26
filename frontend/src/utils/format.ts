export function formatPercentage(value: number): string {
  return `${value.toFixed(2)}%`;
}

export function formatMs(value: number): string {
  if (value < 1) {
    return `${value.toFixed(2)} ms`;
  }
  return `${value.toFixed(1)} ms`;
}

export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function humanizeExplanationStatus(status: string): string {
  switch (status) {
    case 'available':
      return 'AI Insights Ready';
    case 'unavailable_not_configured':
      return 'AI Insights Off';
    case 'unavailable_timeout':
      return 'AI Insights Timed Out';
    case 'unavailable_rate_limited':
      return 'AI Insights Busy';
    case 'unavailable_invalid_response':
      return 'AI Insights Unavailable';
    case 'unavailable_error':
      return 'AI Insights Unavailable';
    case 'unavailable_permanent_error':
      return 'AI Insights Unavailable';
    default:
      return status;
  }
}

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(' ');
}
