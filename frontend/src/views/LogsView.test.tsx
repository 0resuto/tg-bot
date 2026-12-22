import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { LogsView } from './LogsView';
import { LogEvent } from '../types';

const logs: LogEvent[] = [
  {
    id: 1,
    timestamp: '2026-01-01T10:00:00Z',
    user_name: 'Alice',
    text: 'Hello bot',
    status: 'ok',
    bot_reply: 'Hi Alice',
  },
  {
    id: 2,
    timestamp: '2026-01-01T10:01:00Z',
    status: 'error',
    error: 'OpenAI timeout',
    traceback: 'Traceback (most recent call last): ...',
  },
];

describe('LogsView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders the empty state and calls onRefresh from the refresh button', () => {
    const onRefresh = vi.fn();
    render(<LogsView logs={[]} onRefresh={onRefresh} />);

    expect(screen.getByText('Diagnostic Event Logs')).toBeInTheDocument();
    expect(screen.getByText('Event logs are currently empty')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Refresh Logs/ }));
    expect(onRefresh).toHaveBeenCalledTimes(1);
  });

  it('renders log entries including error details and tracebacks', () => {
    render(<LogsView logs={logs} onRefresh={vi.fn()} />);

    expect(screen.queryByText('Event logs are currently empty')).not.toBeInTheDocument();
    expect(screen.getByText('OK')).toBeInTheDocument();
    expect(screen.getByText('ERROR')).toBeInTheDocument();
    expect(screen.getByText('Alice')).toBeInTheDocument();
    expect(screen.getByText('Hello bot')).toBeInTheDocument();
    expect(screen.getByText('OpenAI timeout')).toBeInTheDocument();
    expect(screen.getByText('Show Traceback')).toBeInTheDocument();
    expect(screen.getByText('Traceback (most recent call last): ...')).toBeInTheDocument();
  });
});
