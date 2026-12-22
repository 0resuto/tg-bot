import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { HealthBadge } from './HealthBadge';
import { ChecklistItem } from '../types';

const healthyItem: ChecklistItem = {
  id: 'postgres',
  name: 'PostgreSQL',
  target: '127.0.0.1:5432',
  status: 'ok',
  message: 'Connected',
};

describe('HealthBadge', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders ONLINE for healthy items and OFFLINE with the error for failing ones', () => {
    const { rerender } = render(<HealthBadge item={healthyItem} />);

    expect(screen.getByText('🐘')).toBeInTheDocument();
    expect(screen.getByText('PostgreSQL')).toBeInTheDocument();
    expect(screen.getByText('ONLINE')).toBeInTheDocument();
    expect(screen.queryByText('OFFLINE')).not.toBeInTheDocument();
    expect(screen.getByText('127.0.0.1:5432')).toBeInTheDocument();
    expect(screen.getByText('Connected')).toBeInTheDocument();

    rerender(
      <HealthBadge
        item={{
          ...healthyItem,
          id: 'redis',
          name: 'Redis',
          status: 'error',
          message: 'Fallback message',
          error: 'Connection refused',
        }}
      />,
    );

    expect(screen.getByText('⚡')).toBeInTheDocument();
    expect(screen.getByText('Redis')).toBeInTheDocument();
    expect(screen.getByText('OFFLINE')).toBeInTheDocument();
    expect(screen.queryByText('ONLINE')).not.toBeInTheDocument();
    expect(screen.getByText('Connection refused')).toBeInTheDocument();
    expect(screen.queryByText('Fallback message')).not.toBeInTheDocument();
  });
});
