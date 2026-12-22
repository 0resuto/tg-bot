import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ChatSelector } from './ChatSelector';
import { ChatInfo } from '../types';

const chats: ChatInfo[] = [
  { chat_id: 101, title: 'Friends', created_at: null },
  { chat_id: 202, title: 'Simulated Chat', created_at: null, is_simulator: true },
];

describe('ChatSelector', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders a disabled "(No chats available)" option when there are no chats', () => {
    render(<ChatSelector chats={[]} selectedChatId={null} onSelectChat={vi.fn()} />);

    expect(screen.getByText('Selected Chat:')).toBeInTheDocument();
    const option = screen.getByRole('option', { name: '(No chats available)' });
    expect(option).toBeDisabled();
    expect(option).toHaveValue('');
    expect(screen.getByRole('combobox')).toHaveValue('');
  });

  it('renders chat options and calls onSelectChat with a numeric id on change', () => {
    const onSelectChat = vi.fn();
    render(<ChatSelector chats={chats} selectedChatId={101} onSelectChat={onSelectChat} />);

    const select = screen.getByRole('combobox');
    expect(select).toHaveValue('101');
    expect(screen.getByRole('option', { name: /Friends \(101\)/ })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: /Simulated Chat \(202\)/ })).toBeInTheDocument();

    fireEvent.change(select, { target: { value: '202' } });
    expect(onSelectChat).toHaveBeenCalledTimes(1);
    expect(onSelectChat).toHaveBeenCalledWith(202);
  });
});
