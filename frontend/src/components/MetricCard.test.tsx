import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MetricCard } from './MetricCard';

describe('MetricCard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders icon, title, value and optional subtitle with the selected color style', () => {
    const { container, rerender } = render(
      <MetricCard
        icon="🧠"
        title="Memory Facts"
        value={42}
        subtitle="Extracted assertions"
        color="purple"
      />,
    );

    expect(screen.getByText('🧠')).toBeInTheDocument();
    expect(screen.getByText('Memory Facts')).toBeInTheDocument();
    expect(screen.getByText('42')).toBeInTheDocument();
    expect(screen.getByText('Extracted assertions')).toBeInTheDocument();
    expect(container.firstChild).toHaveClass('border-purple-500/20');

    rerender(<MetricCard icon="🕸️" title="Knowledge Graph" value="3 / 4" />);

    expect(screen.getByText('Knowledge Graph')).toBeInTheDocument();
    expect(screen.getByText('3 / 4')).toBeInTheDocument();
    expect(screen.queryByText('Extracted assertions')).not.toBeInTheDocument();
    expect(container.firstChild).toHaveClass('border-sky-500/20');
  });
});
