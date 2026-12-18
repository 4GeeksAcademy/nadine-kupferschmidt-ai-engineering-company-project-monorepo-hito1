import { track } from "@/services/telemetry";

export type SectionName =
  | "home"
  | "inventory_products"
  | "inventory_orders"
  | "inventory_inbound"
  | "inventory_outbound"
  | "suppliers"
  | "incidents_analysis"
  | "incidents_manager"
  | "incidents_new"
  | "incidents_summary"
  | "account_profile"
  | "account_change_password";

export type FrontendErrorKind = "render_error" | "unhandled_rejection";

const SECTION_BY_ROUTE: Record<string, SectionName> = {
  "/": "home",
  "/inventory/products": "inventory_products",
  "/inventory/orders": "inventory_orders",
  "/inventory/orders/inbound": "inventory_inbound",
  "/inventory/orders/outbound": "inventory_outbound",
  "/suppliers": "suppliers",
  "/incidencias": "incidents_analysis",
  "/gestor-incidencias": "incidents_manager",
  "/gestor-incidencias/nueva": "incidents_new",
  "/gestor-incidencias/resumen": "incidents_summary",
  "/account/profile": "account_profile",
  "/account/change-password": "account_change_password",
};

const ID_SEGMENT = /^(\d+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i;
const ERROR_DEBOUNCE_MS = 5 * 60 * 1000;
const MAX_NAME_LENGTH = 100;
const MAX_ROUTE_LENGTH = 200;

const lastErrorReportAt = new Map<string, number>();

/** Convierte una ruta real en plantilla: los segmentos que son ids pasan a {id}. */
export function toRouteTemplate(pathname: string): string {
  const path = pathname.split(/[?#]/)[0];
  const template = path
    .split("/")
    .map((segment) => (ID_SEGMENT.test(segment) ? "{id}" : segment))
    .join("/");
  return (template || "/").slice(0, MAX_ROUTE_LENGTH);
}

/** Devuelve la sección del plan para una plantilla de ruta, o undefined si no tiene sección. */
export function sectionForRoute(route: string): SectionName | undefined {
  return Object.prototype.hasOwnProperty.call(SECTION_BY_ROUTE, route)
    ? SECTION_BY_ROUTE[route]
    : undefined;
}

/** Solo el nombre del error, nunca el mensaje ni el stack. */
export function errorNameOf(value: unknown): string {
  if (value instanceof Error && value.name) {
    return value.name.slice(0, MAX_NAME_LENGTH);
  }
  return "NonError";
}

/** Envía frontend_error_caught con debounce de 5 minutos por route + error_kind + error_name. */
export function reportFrontendError(
  errorKind: FrontendErrorKind,
  route: string,
  errorName: string,
): void {
  const key = `${route}|${errorKind}|${errorName}`;
  const now = Date.now();
  const last = lastErrorReportAt.get(key);
  if (last !== undefined && now - last < ERROR_DEBOUNCE_MS) return;
  lastErrorReportAt.set(key, now);
  track("frontend_error_caught", {
    route,
    error_kind: errorKind,
    error_name: errorName,
  });
}

export const PRICE_VARIANCE_THROTTLE_MS = 24 * 60 * 60 * 1000;
export const STOCK_THRESHOLD_THROTTLE_MS = 15 * 60 * 1000;

const THROTTLE_STORAGE_PREFIX = "brasaland_telemetry_throttle:";

/** Devuelve true y guarda la marca si la clave no se envió dentro de windowMs. Si localStorage falla, deja pasar el evento. */
export function claimThrottle(key: string, windowMs: number): boolean {
  if (typeof window === "undefined") return false;
  const storageKey = THROTTLE_STORAGE_PREFIX + key;
  try {
    const last = Number(window.localStorage.getItem(storageKey));
    const now = Date.now();
    if (last && now - last < windowMs) return false;
    window.localStorage.setItem(storageKey, String(now));
    return true;
  } catch {
    return true;
  }
}

