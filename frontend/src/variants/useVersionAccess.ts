import { useCallback, useEffect, useState } from 'react';
import { api, ApiError, onSessionRestored } from '../api/client';

/** Delay before an automatic retry after a transient failure. */
export const VERSION_ACCESS_RETRY_MS = 1500;
/** Maximum number of automatic timer retries after the initial request fails. */
export const VERSION_ACCESS_MAX_AUTO_RETRIES = 2;

/** Network failures, non-API errors, and 5xx responses may pass; 4xx responses skip timer retries. */
const isTransient = (error: unknown): boolean => !(error instanceof ApiError) || error.status >= 500;

/** Affordance only; every payload read still rechecks current server authority. */
export function useVersionAccess(projectKey: string, username: string): { allowed: boolean; canManage: boolean; loading: boolean; error: unknown; retry: () => void } {
  const [attempt, setAttempt] = useState(0);
  const identity = projectKey ? JSON.stringify([projectKey, username, attempt]) : null;
  const [state, setState] = useState<{ identity: string; allowed: boolean; canManage: boolean; error: unknown } | null>(null);
  const retry = useCallback(() => setAttempt(value => value + 1), []);

  useEffect(() => {
    if (!identity) return;
    let active = true;
    let generation = 0;
    let autoRetries = 0;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let stopListeners: (() => void) | null = null;

    const clearTimer = () => {
      if (timer !== null) {
        clearTimeout(timer);
        timer = null;
      }
    };

    const detachListeners = () => {
      stopListeners?.();
      stopListeners = null;
    };

    const attachListeners = () => {
      if (stopListeners) return;
      const onRecoverySignal = () => load('event');
      window.addEventListener('focus', onRecoverySignal);
      window.addEventListener('online', onRecoverySignal);
      const stopRestored = onSessionRestored(onRecoverySignal);
      stopListeners = () => {
        window.removeEventListener('focus', onRecoverySignal);
        window.removeEventListener('online', onRecoverySignal);
        stopRestored();
      };
    };

    const load = (source: 'initial' | 'timer' | 'event') => {
      clearTimer();
      const request = ++generation;
      api.listProjects().then(
        projects => {
          if (!active || request !== generation) return;
          detachListeners();
          const project = projects.find(row => row.project_key === projectKey);
          setState({
            identity,
            canManage: !!project?.can_manage,
            allowed: !!project && (project.can_manage || project.roles.includes('lead') || project.roles.includes('adjudicator')),
            error: null,
          });
        },
        error => {
          if (!active || request !== generation) return;
          setState({ identity, canManage: false, allowed: false, error });
          attachListeners();
          if (source !== 'event' && isTransient(error) && autoRetries < VERSION_ACCESS_MAX_AUTO_RETRIES) {
            autoRetries += 1;
            timer = setTimeout(() => {
              timer = null;
              load('timer');
            }, VERSION_ACCESS_RETRY_MS);
          }
        },
      );
    };

    load('initial');
    return () => {
      active = false;
      clearTimer();
      detachListeners();
    };
  }, [identity, projectKey]);

  if (!identity) return { allowed: false, canManage: false, loading: false, error: null, retry };
  const current = state?.identity === identity ? state : null;
  return { allowed: current?.allowed ?? false, canManage: current?.canManage ?? false, loading: !current, error: current?.error ?? null, retry };
}
