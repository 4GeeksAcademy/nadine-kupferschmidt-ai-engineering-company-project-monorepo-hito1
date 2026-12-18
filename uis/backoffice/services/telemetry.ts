import { EVENT_ALLOWLISTS } from "./telemetry-allowlists";

export const SCHEMA_VERSION = "1.0.0";
export const FLUSH_INTERVAL_MS = 10_000;
export const MAX_QUEUE_SIZE = 20;
export const MAX_RETRIES = 3;

const SESSION_STORAGE_KEY = "brasaland_telemetry_session";
const USER_STORAGE_KEY = "brasaland_telemetry_user";
const ANONYMOUS_USER = "anonymous";
const RETRY_BASE_DELAY_MS = 1_000;
const IS_DEVELOPMENT = process.env.NODE_ENV !== "production";

type TelemetryEnvelope = {
  eventId: string;
  timestamp: string;
  sessionId: string;
  userId: string;
  event_type: string;
  schemaVersion: string;
  requestId: string;
  properties: Record<string, unknown>;
};

const queue: TelemetryEnvelope[] = [];
let endpointWarningShown = false;
let browserHooksAttached = false;

function getEndpoint(): string | null {
  const endpoint = process.env.NEXT_PUBLIC_TELEMETRY_ENDPOINT;
  if (!endpoint) {
    if (!endpointWarningShown) {
      endpointWarningShown = true;
      console.warn(
        "Telemetría desactivada: NEXT_PUBLIC_TELEMETRY_ENDPOINT no está definida.",
      );
    }
    return null;
  }
  return endpoint;
}

function getSessionStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function startTelemetrySession(): string {
  const sessionId = crypto.randomUUID();
  try {
    getSessionStorage()?.setItem(SESSION_STORAGE_KEY, sessionId);
  } catch {
    // Sin sessionStorage el id solo vive en memoria del llamador.
  }
  return sessionId;
}

export function endTelemetrySession(): void {
  try {
    getSessionStorage()?.removeItem(SESSION_STORAGE_KEY);
  } catch {
    // Nada que limpiar si el almacenamiento no está disponible.
  }
}

function getSessionId(): string {
  try {
    const storage = getSessionStorage();
    const existing = storage?.getItem(SESSION_STORAGE_KEY);
    if (existing) return existing;
    const sessionId = crypto.randomUUID();
    storage?.setItem(SESSION_STORAGE_KEY, sessionId);
    return sessionId;
  } catch {
    return crypto.randomUUID();
  }
}

export function setTelemetryUser(userId: string | null): void {
  try {
    const storage = getSessionStorage();
    if (!storage) return;
    if (userId) {
      storage.setItem(USER_STORAGE_KEY, userId);
    } else {
      storage.removeItem(USER_STORAGE_KEY);
    }
  } catch {
    // Sin sessionStorage se usará "anonymous".
  }
}

function getUserId(): string {
  try {
    return getSessionStorage()?.getItem(USER_STORAGE_KEY) || ANONYMOUS_USER;
  } catch {
    return ANONYMOUS_USER;
  }
}

function isAllowedEvent(eventType: string): boolean {
  return Object.prototype.hasOwnProperty.call(EVENT_ALLOWLISTS, eventType);
}

// Solo se copian las claves de la allowlist del event_type. Los nombres de las
// claves descartadas se muestran en desarrollo; nunca sus valores.
function filterProperties(
  eventType: string,
  properties: Record<string, unknown>,
): Record<string, unknown> {
  const allowed = new Set(EVENT_ALLOWLISTS[eventType]);
  const kept: Record<string, unknown> = {};
  const dropped: string[] = [];
  for (const key of Object.keys(properties)) {
    if (allowed.has(key)) {
      kept[key] = properties[key];
    } else {
      dropped.push(key);
    }
  }
  if (dropped.length > 0 && IS_DEVELOPMENT) {
    console.warn(
      `Telemetría: "${eventType}" descarta propiedades no permitidas: ${dropped.join(", ")}`,
    );
  }
  return kept;
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function sendWithRetry(
  endpoint: string,
  batch: TelemetryEnvelope[],
): Promise<void> {
  for (let attempt = 0; attempt <= MAX_RETRIES; attempt++) {
    if (attempt > 0) {
      await delay(RETRY_BASE_DELAY_MS * 2 ** (attempt - 1));
    }
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ events: batch }),
        keepalive: true,
      });
      if (response.ok) return;
    } catch {
      // Error de red: se reintenta.
    }
  }
  // Tras agotar los reintentos el lote se descarta.
}

function flush(): Promise<void> {
  const endpoint = getEndpoint();
  if (!endpoint || queue.length === 0) return Promise.resolve();
  const batch = queue.splice(0, queue.length);
  return sendWithRetry(endpoint, batch);
}

function sendRemainingWithBeacon(): void {
  const endpoint = getEndpoint();
  if (!endpoint || queue.length === 0) return;
  const batch = queue.splice(0, queue.length);
  try {
    const blob = new Blob([JSON.stringify({ events: batch })], {
      type: "application/json",
    });
    navigator.sendBeacon(endpoint, blob);
  } catch {
    // La telemetría nunca debe romper la página.
  }
}

function attachBrowserHooks(): void {
  if (browserHooksAttached) return;
  browserHooksAttached = true;
  setInterval(() => {
    void flush();
  }, FLUSH_INTERVAL_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      sendRemainingWithBeacon();
    }
  });
}

export function track(eventType: string, properties: Record<string, unknown>): void {
  // En el servidor no se encola: la cola es de módulo y se compartiría entre peticiones.
  if (typeof window === "undefined") return;
  if (!isAllowedEvent(eventType)) {
    if (IS_DEVELOPMENT) {
      console.warn(`Telemetría: event_type desconocido "${eventType}". Evento no encolado.`);
    }
    return;
  }
  if (!getEndpoint()) return;

  try {
    queue.push({
      eventId: crypto.randomUUID(),
      timestamp: new Date().toISOString(),
      sessionId: getSessionId(),
      userId: getUserId(),
      event_type: eventType,
      schemaVersion: SCHEMA_VERSION,
      requestId: crypto.randomUUID(),
      properties: filterProperties(eventType, properties),
    });
    attachBrowserHooks();
    if (queue.length >= MAX_QUEUE_SIZE) {
      void flush();
    }
  } catch {
    // Un fallo de telemetría no debe afectar a la UI.
  }
}
