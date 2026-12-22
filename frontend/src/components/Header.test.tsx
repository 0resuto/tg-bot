import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { Header } from './Header';
import { StatsResponse } from '../types';

const stats: StatsResponse = {
  all_ready: true,
  checklist: [],
  llm_model: 'gpt-4o-mini',
  memory_backend: 'Neo4j',
  bot_names: ['Bot'],
  enable_simulator: false,
};

describe('Header', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders the healthy and degraded states and calls onRefresh on click', () => {
    const onRefresh = vi.fn();
    const { rerender } = render(
      <Header
        stats={stats}
        botStatus="ready"
        onRefresh={onRefresh}
        isRefreshing={false}
        pollingError={null}
      />,
    );

    expect(screen.getByRole('heading', { name: /Telegram Memory Bot/ })).toBeInTheDocument();
    expect(screen.getByText('Control Panel')).toBeInTheDocument();
    expect(screen.getByText('Knowledge Graph & Bot Monitoring Panel')).toBeInTheDocument();
    expect(screen.getByText('🟢 Ready')).toBeInTheDocument();
    expect(screen.getByText('gpt-4o-mini')).toBeInTheDocument();
    expect(screen.queryByText('Backend Offline')).not.toBeInTheDocument();

    const refreshButton = screen.getByRole('button', { name: /Services Healthy/ });
    expect(refreshButton).toBeEnabled();
    fireEvent.click(refreshButton);
    expect(onRefresh).toHaveBeenCalledTimes(1);

    rerender(
      <Header
        stats={{ ...stats, all_ready: false }}
        botStatus="error"
        onRefresh={onRefresh}
        isRefreshing={false}
      />,
    );

    expect(screen.getByText('🔴 Error')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Service Degradation/ })).toHaveClass(
      'bg-red-950/60',
    );
  });

  it('renders disconnected and refreshing states and allows retrying from the offline pill', () => {
    const onRefresh = vi.fn();
    const { rerender } = render(
      <Header
        stats={null}
        botStatus="error"
        onRefresh={onRefresh}
        isRefreshing={false}
        pollingError="Connection refused"
      />,
    );

    expect(screen.getByText('Backend Offline')).toBeInTheDocument();
    expect(screen.getByText('⚪ Disconnected')).toBeInTheDocument();
    expect(screen.getByText('OpenAI')).toBeInTheDocument();

    const unreachableButton = screen.getByRole('button', { name: /Backend Unreachable/ });
    expect(unreachableButton).toBeEnabled();
    expect(unreachableButton).toHaveAttribute(
      'title',
      'Backend is unreachable: Connection refused',
    );

    fireEvent.click(screen.getByText('Backend Offline'));
    expect(onRefresh).toHaveBeenCalledTimes(1);

    rerender(
      <Header
        stats={null}
        botStatus="error"
        onRefresh={onRefresh}
        isRefreshing={true}
        pollingError="Connection refused"
      />,
    );

    const checkingButton = screen.getByRole('button', { name: /Checking/ });
    expect(checkingButton).toBeDisabled();
  });
});
