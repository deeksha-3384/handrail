import { useEffect, useRef } from "react";
import type { SseEventName } from "./types";

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/v1";

type Handlers = Partial<Record<SseEventName, (data: unknown) => void>>;

/**
 * Opens one SSE connection to GET /v1/events and dispatches named events
 * (proposal.created, proposal.updated, run.updated, arena.progress,
 * scorecard.updated, audit.appended) to the matching handler.
 * EventSource reconnects automatically on drop; we just log drops.
 */
export function useHandrailEvents(handlers: Handlers) {
  const handlersRef = useRef(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    const source = new EventSource(`${BASE_URL}/events`);

    const eventNames: SseEventName[] = [
      "proposal.created", "proposal.updated", "run.updated",
      "arena.progress", "scorecard.updated", "audit.appended",
    ];

    const listeners = eventNames.map((name) => {
      const listener = (e: MessageEvent) => {
        const handler = handlersRef.current[name];
        if (!handler) return;
        try {
          handler(JSON.parse(e.data));
        } catch (err) {
          console.error(`Failed to parse SSE payload for ${name}`, err);
        }
      };
      source.addEventListener(name, listener);
      return { name, listener };
    });

    source.onerror = () => {
      console.warn("SSE connection dropped — browser will retry automatically");
    };

    return () => {
      listeners.forEach(({ name, listener }) => source.removeEventListener(name, listener));
      source.close();
    };
  }, []);
}