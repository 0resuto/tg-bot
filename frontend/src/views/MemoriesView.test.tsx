import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoriesView } from './MemoriesView';
import { MemoryFact } from '../types';

const memories: MemoryFact[] = [
  { subject: 'Alice', fact_text: 'Alice loves coffee', created_at: null },
  { subject: 'Bob', fact_text: 'Bob plays guitar', created_at: '2026-01-01T10:00:00Z' },
  { subject: 'Alice', fact_text: 'Alice lives in Paris', created_at: null },
];

describe('MemoriesView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders all facts, subject options and calls onRefresh from the refresh button', () => {
    const onRefresh = vi.fn();
    render(<MemoriesView memories={memories} onRefresh={onRefresh} />);

    expect(screen.getByText('Knowledge Base & Facts')).toBeInTheDocument();
    expect(screen.getByText('Alice loves coffee')).toBeInTheDocument();
    expect(screen.getByText('Bob plays guitar')).toBeInTheDocument();
    expect(screen.getByText('Alice lives in Paris')).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'All subjects (2)' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Alice' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Bob' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Refresh List/ }));
    expect(onRefresh).toHaveBeenCalledTimes(1);
  });

  it('filters facts by search term across fact text and subject', () => {
    render(<MemoriesView memories={memories} onRefresh={vi.fn()} />);

    const search = screen.getByPlaceholderText('Search fact contents...');

    fireEvent.change(search, { target: { value: 'GUITAR' } });
    expect(screen.getByText('Bob plays guitar')).toBeInTheDocument();
    expect(screen.queryByText('Alice loves coffee')).not.toBeInTheDocument();
    expect(screen.queryByText('Alice lives in Paris')).not.toBeInTheDocument();

    fireEvent.change(search, { target: { value: 'alice' } });
    expect(screen.getByText('Alice loves coffee')).toBeInTheDocument();
    expect(screen.getByText('Alice lives in Paris')).toBeInTheDocument();
    expect(screen.queryByText('Bob plays guitar')).not.toBeInTheDocument();

    fireEvent.change(search, { target: { value: 'no-such-fact' } });
    expect(screen.getByText('No facts found')).toBeInTheDocument();
  });

  it('filters facts by selected subject and shows the empty state when nothing matches', () => {
    render(<MemoriesView memories={memories} onRefresh={vi.fn()} />);

    const subjectSelect = screen.getByRole('combobox');
    fireEvent.change(subjectSelect, { target: { value: 'Bob' } });

    expect(screen.getByText('Bob plays guitar')).toBeInTheDocument();
    expect(screen.queryByText('Alice loves coffee')).not.toBeInTheDocument();
    expect(screen.queryByText('Alice lives in Paris')).not.toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('Search fact contents...'), {
      target: { value: 'coffee' },
    });
    expect(screen.getByText('No facts found')).toBeInTheDocument();
    expect(screen.getByText('Try adjusting your search or filter parameters')).toBeInTheDocument();
  });
});
