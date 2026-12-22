import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ErrorBanner } from './ErrorBanner';

describe('ErrorBanner', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders the title, error message and optional details, and handles dismissal', () => {
    const onDismiss = vi.fn();
    const { rerender } = render(
      <ErrorBanner
        title="Pipeline execution failed"
        error="Upstream timeout"
        details="Traceback (most recent call last): ..."
        onDismiss={onDismiss}
      />,
    );

    expect(screen.getByText('Pipeline execution failed')).toBeInTheDocument();
    expect(screen.getByText('Upstream timeout')).toBeInTheDocument();
    expect(screen.getByText('Show Exception Traceback')).toBeInTheDocument();
    expect(screen.getByText('Traceback (most recent call last): ...')).toBeInTheDocument();

    rerender(<ErrorBanner title="Network error" error="Failed to fetch" onDismiss={onDismiss} />);

    expect(screen.getByText('Network error')).toBeInTheDocument();
    expect(screen.getByText('Failed to fetch')).toBeInTheDocument();
    expect(screen.queryByText('Show Exception Traceback')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '✕' }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});
