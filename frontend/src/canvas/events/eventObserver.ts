import type { JSONValue } from "../../types/appSpec";

export type RuntimeEventType =
  | "interaction"
  | "input"
  | "lifecycle"
  | "render_error"
  | "state_conflict"
  | "mutation_failure"
  | "performance";

export interface RuntimeEvent {
  event_id: string;
  app_id: string;
  component_id: string;
  event_type: RuntimeEventType;
  source: "dom" | "agent" | "runtime";
  timestamp: string;
  payload: Record<string, JSONValue>;
  app_version: number;
}

const IGNORED_DOM_EVENTS = new Set(["mousemove", "mouseover", "mouseout", "pointermove"]);

export class EventObserver {
  private readonly seenIds = new Set<string>();
  private readonly buffer: RuntimeEvent[] = [];

  record(
    appId: string,
    componentId: string,
    eventType: RuntimeEventType,
    source: "dom" | "agent" | "runtime",
    appVersion: number,
    payload: Record<string, JSONValue> = {},
    rawDomEventName?: string,
    explicitEventId?: string
  ): RuntimeEvent | null {
    if (rawDomEventName && IGNORED_DOM_EVENTS.has(rawDomEventName)) {
      return null;
    }

    const eventId =
      explicitEventId ||
      (typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `evt-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`);

    if (this.seenIds.has(eventId)) {
      return null;
    }
    this.seenIds.add(eventId);

    const evt: RuntimeEvent = {
      event_id: eventId,
      app_id: appId,
      component_id: componentId,
      event_type: eventType,
      source,
      timestamp: new Date().toISOString(),
      payload,
      app_version: appVersion,
    };
    this.buffer.push(evt);
    return evt;
  }

  flushBatch(): RuntimeEvent[] {
    const copy = [...this.buffer];
    this.buffer.length = 0;
    return copy;
  }

  peekBuffer(): RuntimeEvent[] {
    return [...this.buffer];
  }
}
