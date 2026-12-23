import { useEffect, useRef, useState } from 'react';
import { apiUrl } from '../api';

/**
 * Subscribe to VOXORA real-time SSE invalidation events with automatic reconnect
 * and a gentle fallback polling interval so Government & Priority portals always
 * stay live without manual refreshes.
 */
export function useRealtimeUpdates(onUpdate: () => void, pollIntervalMs = 10000): boolean {
  const [connected, setConnected] = useState(false);
  const cbRef = useRef(onUpdate);
  cbRef.current = onUpdate;

  useEffect(() => {
    let closed = false;
    let es: EventSource | null = null;
    let retryTimer: number | null = null;

    const connect = () => {
      if (closed || typeof EventSource === 'undefined') return;
      try {
        es = new EventSource(apiUrl('/api/events/stream'));
        es.addEventListener('connected', () => {
          if (!closed) setConnected(true);
        });
        es.addEventListener('update', () => {
          if (!closed) cbRef.current();
        });
        es.onerror = () => {
          if (!closed) setConnected(false);
          if (es) {
            es.close();
            es = null;
          }
          if (!closed && retryTimer === null) {
            retryTimer = window.setTimeout(() => {
              retryTimer = null;
              connect();
            }, 5000);
          }
        };
      } catch {
        setConnected(false);
      }
    };

    connect();

    // Gentle fallback poll in case a proxy buffers SSE
    const poll = window.setInterval(() => {
      if (!closed && document.visibilityState === 'visible') {
        cbRef.current();
      }
    }, pollIntervalMs);

    return () => {
      closed = true;
      if (es) es.close();
      if (retryTimer !== null) window.clearTimeout(retryTimer);
      window.clearInterval(poll);
    };
  }, [pollIntervalMs]);

  return connected;
}
