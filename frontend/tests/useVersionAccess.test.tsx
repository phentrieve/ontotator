import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { api, ApiError, NetworkError, notifySessionRestored, type ProjectSummary } from '../src/api/client';
import { useVersionAccess, VERSION_ACCESS_MAX_AUTO_RETRIES, VERSION_ACCESS_RETRY_MS } from '../src/variants/useVersionAccess';

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });
const project = (key: string, roles: ProjectSummary['roles'], can_manage = false): ProjectSummary => ({ project_key: key, roles, can_manage } as ProjectSummary);

it.each([['annotator', false], ['lead', true], ['adjudicator', true]] as const)('derives current %s capability and denies while loading', async (role, allowed) => {
  vi.spyOn(api, 'listProjects').mockResolvedValue([project('p', [role])]);
  const { result } = renderHook(() => useVersionAccess('p', 'alice'));
  expect(result.current.allowed).toBe(false);
  expect(result.current.loading).toBe(true);
  await waitFor(() => expect(result.current.loading).toBe(false));
  expect(result.current.allowed).toBe(allowed);
});

it('keeps role unions and administrative capability within their project', async () => {
  vi.spyOn(api, 'listProjects').mockResolvedValue([project('p', ['annotator', 'adjudicator']), project('q', ['annotator']), project('admin', [], true)]);
  const { result, rerender } = renderHook(({ key }) => useVersionAccess(key, 'alice'), { initialProps: { key: 'p' } });
  await waitFor(() => expect(result.current.allowed).toBe(true));
  rerender({ key: 'q' });
  expect(result.current.allowed).toBe(false);
  await waitFor(() => expect(result.current.loading).toBe(false));
  expect(result.current.allowed).toBe(false);
  rerender({ key: 'admin' });
  await waitFor(() => expect(result.current.allowed).toBe(true));
});

it('denies failures, recovers on retry, and discards a prior identity response', async () => {
  let finish!: (value: ProjectSummary[]) => void;
  const request = vi.spyOn(api, 'listProjects').mockImplementationOnce(() => new Promise(resolve => { finish = resolve; })).mockRejectedValueOnce(new Error('Offline')).mockResolvedValue([project('p', ['lead'])]);
  const { result, rerender } = renderHook(({ username }) => useVersionAccess('p', username), { initialProps: { username: 'alice' } });
  rerender({ username: 'bob' });
  await waitFor(() => expect(result.current.error).toBeTruthy());
  await act(async () => finish([project('p', ['lead'])]));
  expect(result.current.allowed).toBe(false);
  act(() => result.current.retry());
  expect(result.current.allowed).toBe(false);
  await waitFor(() => expect(result.current.allowed).toBe(true));
  expect(request).toHaveBeenCalledTimes(3);
});

it('skips requesting projects when projectKey is empty', async () => {
  const request = vi.spyOn(api, 'listProjects').mockResolvedValue([project('p', ['lead'], true)]);
  const { result, rerender } = renderHook(({ key }) => useVersionAccess(key, 'alice'), { initialProps: { key: '' } });
  expect(result.current).toMatchObject({ allowed: false, canManage: false, loading: false, error: null });
  expect(request).not.toHaveBeenCalled();

  rerender({ key: 'p' });
  expect(result.current.loading).toBe(true);
  await waitFor(() => expect(result.current.allowed).toBe(true));
  expect(result.current.canManage).toBe(true);
  expect(request).toHaveBeenCalledTimes(1);

  rerender({ key: '' });
  expect(result.current).toMatchObject({ allowed: false, canManage: false, loading: false, error: null });
  expect(request).toHaveBeenCalledTimes(1);
});

it.each([
  ['NetworkError', new NetworkError(new TypeError('Failed to fetch'))],
  ['TypeError', new TypeError('net::ERR_NETWORK_CHANGED')],
  ['5xx ApiError', new ApiError(503, 'Unavailable')],
])('automatically retries in-place after a transient %s and clears timers on recovery', async (_label, failure) => {
  vi.useFakeTimers();
  let finishRetry!: (value: ProjectSummary[]) => void;
  const request = vi.spyOn(api, 'listProjects')
    .mockRejectedValueOnce(failure)
    .mockImplementationOnce(() => new Promise(resolve => { finishRetry = resolve; }));

  const { result } = renderHook(() => useVersionAccess('p', 'alice'));
  await act(async () => {});
  expect(result.current.loading).toBe(false);
  expect(result.current.allowed).toBe(false);
  expect(result.current.error).toBe(failure);
  expect(vi.getTimerCount()).toBe(1);

  // Automatic retry runs in-place without flashing loading: true.
  await act(async () => { await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS); });
  expect(request).toHaveBeenCalledTimes(2);
  expect(result.current.loading).toBe(false);
  expect(result.current.error).toBe(failure);

  await act(async () => { finishRetry([project('p', ['lead'], true)]); });
  expect(result.current).toMatchObject({ allowed: true, canManage: true, loading: false, error: null });
  expect(vi.getTimerCount()).toBe(0);

  // Recovery detaches listeners so subsequent events do not re-fetch.
  await act(async () => {
    window.dispatchEvent(new Event('focus'));
    window.dispatchEvent(new Event('online'));
    notifySessionRestored();
  });
  expect(request).toHaveBeenCalledTimes(2);
});

it('skips automatic timer retries on 4xx ApiError but still recovers on session restore', async () => {
  vi.useFakeTimers();
  const unauthorized = new ApiError(401, 'Not authenticated', 'NOT_AUTHENTICATED');
  const request = vi.spyOn(api, 'listProjects')
    .mockRejectedValueOnce(unauthorized)
    .mockResolvedValueOnce([project('p', ['lead'])]);

  const { result } = renderHook(() => useVersionAccess('p', 'alice'));
  await act(async () => {});
  expect(result.current.error).toBe(unauthorized);
  expect(result.current.loading).toBe(false);
  expect(vi.getTimerCount()).toBe(0);

  await act(async () => { await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS * 5); });
  expect(request).toHaveBeenCalledTimes(1);

  await act(async () => { notifySessionRestored(); });
  expect(request).toHaveBeenCalledTimes(2);
  expect(result.current).toMatchObject({ allowed: true, loading: false, error: null });
});

it.each([
  ['window focus', () => window.dispatchEvent(new Event('focus'))],
  ['window online', () => window.dispatchEvent(new Event('online'))],
  ['session restore', () => notifySessionRestored()],
])('stops automatic retries after max attempts and recovers on %s', async (_label, trigger) => {
  vi.useFakeTimers();
  const failure = new NetworkError(new TypeError('Offline'));
  const request = vi.spyOn(api, 'listProjects');
  for (let i = 0; i <= VERSION_ACCESS_MAX_AUTO_RETRIES; i += 1) {
    request.mockRejectedValueOnce(failure);
  }
  request.mockResolvedValueOnce([project('p', ['adjudicator'])]);

  const { result } = renderHook(() => useVersionAccess('p', 'alice'));
  await act(async () => {});
  expect(request).toHaveBeenCalledTimes(1);

  for (let retryIndex = 1; retryIndex <= VERSION_ACCESS_MAX_AUTO_RETRIES; retryIndex += 1) {
    expect(vi.getTimerCount()).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS); });
    expect(request).toHaveBeenCalledTimes(1 + retryIndex);
  }

  expect(vi.getTimerCount()).toBe(0);
  await act(async () => { await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS * 5); });
  expect(request).toHaveBeenCalledTimes(1 + VERSION_ACCESS_MAX_AUTO_RETRIES);
  expect(result.current.error).toBe(failure);
  expect(result.current.allowed).toBe(false);

  await act(async () => { trigger(); });
  expect(request).toHaveBeenCalledTimes(2 + VERSION_ACCESS_MAX_AUTO_RETRIES);
  expect(result.current).toMatchObject({ allowed: true, loading: false, error: null });
  expect(vi.getTimerCount()).toBe(0);
});

it('discards stale in-place retry responses when a newer recovery trigger resolves first', async () => {
  vi.useFakeTimers();
  let finishFirstRetry!: (value: ProjectSummary[]) => void;
  const request = vi.spyOn(api, 'listProjects')
    .mockRejectedValueOnce(new NetworkError(new TypeError('Offline')))
    .mockImplementationOnce(() => new Promise(resolve => { finishFirstRetry = resolve; }))
    .mockResolvedValueOnce([project('p', ['lead'], true)]);

  const { result } = renderHook(() => useVersionAccess('p', 'alice'));
  await act(async () => {});
  await act(async () => { window.dispatchEvent(new Event('focus')); });
  await act(async () => { window.dispatchEvent(new Event('online')); });
  expect(result.current).toMatchObject({ allowed: true, canManage: true, error: null });

  await act(async () => { finishFirstRetry([project('p', ['annotator'], false)]); });
  expect(result.current).toMatchObject({ allowed: true, canManage: true, error: null });
  expect(request).toHaveBeenCalledTimes(3);
});

it('cleans up pending retry timers and event listeners on unmount and identity change', async () => {
  vi.useFakeTimers();
  const request = vi.spyOn(api, 'listProjects').mockRejectedValue(new NetworkError(new TypeError('Offline')));

  const { unmount } = renderHook(() => useVersionAccess('p', 'alice'));
  await act(async () => {});
  expect(request).toHaveBeenCalledTimes(1);
  expect(vi.getTimerCount()).toBe(1);

  unmount();
  expect(vi.getTimerCount()).toBe(0);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS * 5);
    window.dispatchEvent(new Event('focus'));
    window.dispatchEvent(new Event('online'));
    notifySessionRestored();
  });
  expect(request).toHaveBeenCalledTimes(1);

  // Verify manual retry cleans up prior timers and listeners.
  request.mockClear();
  request
    .mockRejectedValueOnce(new NetworkError(new TypeError('Offline')))
    .mockResolvedValueOnce([project('p', ['lead'])]);
  const hook = renderHook(({ key }) => useVersionAccess(key, 'alice'), { initialProps: { key: 'p' } });
  await act(async () => {});
  expect(vi.getTimerCount()).toBe(1);

  await act(async () => { hook.result.current.retry(); });
  expect(hook.result.current).toMatchObject({ allowed: true, loading: false, error: null });
  expect(vi.getTimerCount()).toBe(0);
  expect(request).toHaveBeenCalledTimes(2);

  await act(async () => {
    await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS * 5);
    window.dispatchEvent(new Event('focus'));
    window.dispatchEvent(new Event('online'));
    notifySessionRestored();
  });
  expect(request).toHaveBeenCalledTimes(2);

  // Verify identity change cleans up prior timers and listeners.
  request.mockClear();
  request
    .mockRejectedValueOnce(new NetworkError(new TypeError('Offline')))
    .mockResolvedValueOnce([project('q', ['lead'])]);
  hook.rerender({ key: 'x' });
  await act(async () => {});
  expect(vi.getTimerCount()).toBe(1);

  hook.rerender({ key: 'q' });
  await act(async () => {});
  expect(hook.result.current).toMatchObject({ allowed: true, loading: false, error: null });
  expect(vi.getTimerCount()).toBe(0);
  expect(request).toHaveBeenCalledTimes(2);

  await act(async () => {
    await vi.advanceTimersByTimeAsync(VERSION_ACCESS_RETRY_MS * 5);
    window.dispatchEvent(new Event('focus'));
    window.dispatchEvent(new Event('online'));
    notifySessionRestored();
  });
  expect(request).toHaveBeenCalledTimes(2);
});
