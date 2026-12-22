import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from './api';

function mockResponse(body: unknown, init: { ok?: boolean; status?: number } = {}): Response {
  return {
    ok: init.ok ?? true,
    status: init.status ?? 200,
    json: vi.fn().mockResolvedValue(body),
  } as unknown as Response;
}

async function captureError(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
    return null;
  } catch (err) {
    return err;
  }
}

describe('api service', () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    fetchMock.mockReset();
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('getHealth fetches /api/health and returns the parsed checklist', async () => {
    const health = { all_ready: true, items: [], checked_at: '2026-01-01T00:00:00Z' };
    fetchMock.mockResolvedValueOnce(mockResponse(health));

    await expect(api.getHealth()).resolves.toEqual(health);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith('/api/health', undefined);
  });

  it('getChats returns data.chats and falls back to an empty array', async () => {
    const chats = [{ chat_id: 1, title: 'Friends', created_at: null }];
    fetchMock
      .mockResolvedValueOnce(mockResponse({ chats }))
      .mockResolvedValueOnce(mockResponse({}));

    await expect(api.getChats()).resolves.toEqual(chats);
    await expect(api.getChats()).resolves.toEqual([]);
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/chats', undefined);
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/chats', undefined);
  });

  it('getGraph and getMemories build chat_id query strings and return payloads with fallbacks', async () => {
    const graph = {
      success: true,
      nodes: [],
      edges: [],
      stats: { nodes_count: 0, edges_count: 0 },
    };
    const facts = [{ subject: 'Alice', fact_text: 'Loves coffee', created_at: null }];
    fetchMock
      .mockResolvedValueOnce(mockResponse(graph))
      .mockResolvedValueOnce(mockResponse({ facts }))
      .mockResolvedValueOnce(mockResponse({}));

    await expect(api.getGraph(42)).resolves.toEqual(graph);
    await expect(api.getMemories(7)).resolves.toEqual(facts);
    await expect(api.getMemories(7)).resolves.toEqual([]);

    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/graph?chat_id=42', undefined);
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/memories?chat_id=7', undefined);
    expect(fetchMock).toHaveBeenNthCalledWith(3, '/api/memories?chat_id=7', undefined);
  });

  it('getContext appends chat_id only when provided and falls back to []', async () => {
    const messages = [
      {
        message_id: 1,
        user_id: 10,
        display_name: 'Alice',
        text: 'Hello',
        timestamp: '2026-01-01T00:00:00Z',
      },
    ];
    fetchMock
      .mockResolvedValueOnce(mockResponse({ messages }))
      .mockResolvedValueOnce(mockResponse({ messages }))
      .mockResolvedValueOnce(mockResponse({}));

    await expect(api.getContext(5)).resolves.toEqual(messages);
    await expect(api.getContext()).resolves.toEqual(messages);
    await expect(api.getContext()).resolves.toEqual([]);
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/context?chat_id=5', undefined);
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/context', undefined);
    expect(fetchMock).toHaveBeenNthCalledWith(3, '/api/context', undefined);
  });

  it('getStats appends chat_id only when provided', async () => {
    const stats = {
      all_ready: true,
      checklist: [],
      llm_model: 'gpt-4o-mini',
      memory_backend: 'Neo4j',
      bot_names: ['Bot'],
      enable_simulator: false,
    };
    fetchMock.mockResolvedValueOnce(mockResponse(stats)).mockResolvedValueOnce(mockResponse(stats));

    await expect(api.getStats(3)).resolves.toEqual(stats);
    await expect(api.getStats()).resolves.toEqual(stats);
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/stats?chat_id=3', undefined);
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/stats', undefined);
  });

  it('getLogs, getSimulatorPresets and getImportStatus call their endpoints', async () => {
    const logs = { current_status: 'idle', last_error: null, logs: [] };
    const presets = { users: [], presets: [] };
    const status = {
      status: 'idle',
      total_episodes: 0,
      processed_episodes: 0,
      progress_percent: 0,
      current_stage: 'idle',
    };
    fetchMock
      .mockResolvedValueOnce(mockResponse(logs))
      .mockResolvedValueOnce(mockResponse(presets))
      .mockResolvedValueOnce(mockResponse(status));

    await expect(api.getLogs()).resolves.toEqual(logs);
    await expect(api.getSimulatorPresets()).resolves.toEqual(presets);
    await expect(api.getImportStatus()).resolves.toEqual(status);
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      '/api/logs',
      '/api/simulator/presets',
      '/api/import/status',
    ]);
  });

  it('sendSimulatedMessage POSTs a JSON payload and returns the response', async () => {
    const payload = { user_id: 1, user_name: 'Alice', text: 'Hello bot', reply_to_bot: true };
    const response = { success: true, bot_reply: 'Hi Alice' };
    fetchMock.mockResolvedValueOnce(mockResponse(response));

    await expect(api.sendSimulatedMessage(payload)).resolves.toEqual(response);
    expect(fetchMock).toHaveBeenCalledWith('/api/simulator/send_message', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  });

  it('previewImport and startImport POST JSON payloads to their endpoints', async () => {
    const previewPayload = { data: { name: 'export', messages: [] }, chat_id: null };
    const previewResponse = {
      chat_id: 1,
      chat_title: 'Export',
      total_raw_messages: 0,
      meaningful_messages: 0,
      dropped_noise_messages: 0,
      noise_percentage: 0,
      total_episodes: 0,
      members_count: 0,
      members: [],
      sample_episodes: [],
    };
    const startPayload = { data: { name: 'export', messages: [] }, chat_id: 1, no_db: true };
    const startResponse = {
      status: 'running',
      total_episodes: 0,
      processed_episodes: 0,
      progress_percent: 0,
      current_stage: 'starting',
    };
    fetchMock
      .mockResolvedValueOnce(mockResponse(previewResponse))
      .mockResolvedValueOnce(mockResponse(startResponse));

    await expect(api.previewImport(previewPayload)).resolves.toEqual(previewResponse);
    await expect(api.startImport(startPayload)).resolves.toEqual(startResponse);

    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/import/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(previewPayload),
    });
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/import/start', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(startPayload),
    });
  });

  it('cancelImport sends a POST request without a body', async () => {
    const response = { cancelled: true, message: 'Import cancelled' };
    fetchMock.mockResolvedValueOnce(mockResponse(response));

    await expect(api.cancelImport()).resolves.toEqual(response);
    expect(fetchMock).toHaveBeenCalledWith('/api/import/cancel', { method: 'POST' });
  });

  it('throws ApiError using the JSON error or message field', async () => {
    fetchMock
      .mockResolvedValueOnce(mockResponse({ error: 'Chat not found' }, { ok: false, status: 404 }))
      .mockResolvedValueOnce(
        mockResponse({ error: '', message: 'Validation failed' }, { ok: false, status: 422 }),
      );

    const fromErrorField = await captureError(api.getGraph(99));
    expect(fromErrorField).toBeInstanceOf(ApiError);
    expect(fromErrorField).toBeInstanceOf(Error);
    expect(fromErrorField).toMatchObject({
      name: 'ApiError',
      status: 404,
      message: 'Chat not found',
    });

    const fromMessageField = await captureError(api.previewImport({ data: {} }));
    expect(fromMessageField).toBeInstanceOf(ApiError);
    expect(fromMessageField).toMatchObject({
      name: 'ApiError',
      status: 422,
      message: 'Validation failed',
    });
  });

  it('falls back to "HTTP <status>" when the error body has no message or is not JSON', async () => {
    fetchMock
      .mockResolvedValueOnce(mockResponse({ detail: 'unexpected' }, { ok: false, status: 503 }))
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        json: vi.fn().mockRejectedValue(new SyntaxError('Unexpected token < in JSON')),
      } as unknown as Response);

    const missingFields = await captureError(api.getHealth());
    expect(missingFields).toBeInstanceOf(ApiError);
    expect(missingFields).toMatchObject({ name: 'ApiError', status: 503, message: 'HTTP 503' });

    const nonJsonBody = await captureError(api.getHealth());
    expect(nonJsonBody).toBeInstanceOf(ApiError);
    expect(nonJsonBody).toMatchObject({ name: 'ApiError', status: 500, message: 'HTTP 500' });
  });

  it('propagates network failures from fetch', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));

    await expect(api.getHealth()).rejects.toThrow('Failed to fetch');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
