import type { ComponentProps } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { Sidebar } from './Sidebar';
import { ChatInfo } from '../types';

const chats: ChatInfo[] = [{ chat_id: 101, title: 'Friends', created_at: null }];

function renderSidebar(overrides: Partial<ComponentProps<typeof Sidebar>> = {}) {
  const props: ComponentProps<typeof Sidebar> = {
    activeTab: 'overview',
    onSelectTab: vi.fn(),
    chats,
    selectedChatId: 101,
    onSelectChat: vi.fn(),
    enableSimulator: false,
    factsCount: 0,
    messagesCount: 0,
    ...overrides,
  };
  return { props, ...render(<Sidebar {...props} />) };
}

describe('Sidebar', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders navigation items, badges and active state, and calls onSelectTab on click', () => {
    const onSelectTab = vi.fn();
    renderSidebar({ onSelectTab, factsCount: 5, messagesCount: 3 });

    expect(screen.getByText('Navigation & Monitoring')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Overview/ })).toHaveClass('bg-sky-600');
    expect(screen.getByRole('button', { name: /Knowledge Graph/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Memory Facts/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Redis Context/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Chat Importer/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Administration/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Event Logs/ })).toBeInTheDocument();
    expect(screen.getByText('5')).toBeInTheDocument();
    expect(screen.getByText('3')).toBeInTheDocument();
    expect(screen.getByText('Telegram Memory Bot v0.1')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Memory Facts/ }));
    expect(onSelectTab).toHaveBeenLastCalledWith('memories');

    fireEvent.click(screen.getByRole('button', { name: /Knowledge Graph/ }));
    expect(onSelectTab).toHaveBeenLastCalledWith('graph');
    expect(onSelectTab).toHaveBeenCalledTimes(2);
  });

  it('shows the simulator sandbox only when enabled and selects it on click', () => {
    const { props, rerender } = renderSidebar({ enableSimulator: false });

    expect(screen.queryByRole('button', { name: /Chat Simulator/ })).not.toBeInTheDocument();
    expect(screen.queryByText('Testing Sandbox')).not.toBeInTheDocument();

    rerender(<Sidebar {...props} enableSimulator={true} />);

    expect(screen.getByText('Testing Sandbox')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Chat Simulator/ }));
    expect(props.onSelectTab).toHaveBeenCalledWith('simulator');
  });
});
