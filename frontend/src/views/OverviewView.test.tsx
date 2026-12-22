import type { ComponentProps } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { OverviewView } from './OverviewView';
import { ChecklistItem, StatsResponse } from '../types';

const stats: StatsResponse = {
  all_ready: true,
  checklist: [],
  llm_model: 'gpt-4o-mini',
  memory_backend: 'Neo4j',
  bot_names: ['Bot'],
  enable_simulator: false,
};

const checklist: ChecklistItem[] = [
  {
    id: 'openai',
    name: 'OpenAI API',
    target: 'api.openai.com',
    status: 'ok',
    message: 'Reachable',
  },
  {
    id: 'redis',
    name: 'Redis',
    target: '127.0.0.1:6379',
    status: 'error',
    message: 'Unavailable',
    error: 'Connection refused',
  },
];

function renderOverview(overrides: Partial<ComponentProps<typeof OverviewView>> = {}) {
  const props: ComponentProps<typeof OverviewView> = {
    stats,
    checklist,
    factsCount: 12,
    graphNodesCount: 34,
    graphEdgesCount: 56,
    contextMessagesCount: 7,
    onNavigate: vi.fn(),
    onRefreshHealth: vi.fn(),
    isRefreshingHealth: false,
    ...overrides,
  };
  return { props, ...render(<OverviewView {...props} />) };
}

describe('OverviewView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders metric cards, stats values and health badges, with fallbacks when stats are missing', () => {
    const { props, rerender } = renderOverview();

    expect(screen.getByText('System Status Overview')).toBeInTheDocument();
    expect(screen.getByText('Memory Facts')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(screen.getByText('34 / 56')).toBeInTheDocument();
    expect(screen.getByText('Nodes / Edges in Neo4j')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
    expect(screen.getByText('gpt-4o-mini')).toBeInTheDocument();
    expect(screen.getByText('Memory: Neo4j')).toBeInTheDocument();

    expect(screen.getByText('OpenAI API')).toBeInTheDocument();
    expect(screen.getByText('ONLINE')).toBeInTheDocument();
    expect(screen.getByText('Reachable')).toBeInTheDocument();
    expect(screen.getByText('Redis')).toBeInTheDocument();
    expect(screen.getByText('OFFLINE')).toBeInTheDocument();
    expect(screen.getByText('Connection refused')).toBeInTheDocument();

    rerender(
      <OverviewView
        {...props}
        stats={null}
        checklist={[]}
        graphNodesCount={0}
        graphEdgesCount={0}
        isRefreshingHealth={true}
      />,
    );

    expect(screen.getByText('gpt-4o')).toBeInTheDocument();
    expect(screen.getByText('Memory: Neo4j')).toBeInTheDocument();
    expect(screen.getByText('0 / 0')).toBeInTheDocument();
    expect(screen.queryByText('ONLINE')).not.toBeInTheDocument();
    expect(screen.queryByText('OFFLINE')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Checking/ })).toBeDisabled();
  });

  it('navigates from quick access tiles and triggers a health re-check', () => {
    const onNavigate = vi.fn();
    const onRefreshHealth = vi.fn();
    renderOverview({ onNavigate, onRefreshHealth });

    fireEvent.click(screen.getByText('Interactive Knowledge Graph'));
    expect(onNavigate).toHaveBeenLastCalledWith('graph');

    fireEvent.click(screen.getByText('Memory Facts & Retrieval'));
    expect(onNavigate).toHaveBeenLastCalledWith('memories');

    fireEvent.click(screen.getByText('System Configuration'));
    expect(onNavigate).toHaveBeenLastCalledWith('admin');
    expect(onNavigate).toHaveBeenCalledTimes(3);

    const recheckButton = screen.getByRole('button', { name: /Re-check/ });
    fireEvent.click(recheckButton);
    expect(onRefreshHealth).toHaveBeenCalledTimes(1);
  });
});
