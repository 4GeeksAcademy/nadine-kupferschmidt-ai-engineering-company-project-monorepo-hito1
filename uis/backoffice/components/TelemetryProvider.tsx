"use client";

import { usePathname } from "next/navigation";
import { useReportWebVitals } from "next/web-vitals";
import { useEffect, useRef } from "react";
import { track } from "@/services/telemetry";
import {
  errorNameOf,
  reportFrontendError,
  sectionForRoute,
  toRouteTemplate,
  type SectionName,
} from "@/services/telemetry-frontend";

// Muestreo del plan: 50% de las cargas de página.
const PAGE_LOAD_SAMPLE_RATE = 0.5;

type PageLoad = {
  route: string;
  sampled: boolean;
  ttfbMs?: number;
  sent: boolean;
};

export default function TelemetryProvider() {
  const pathname = usePathname();
  const previousSectionRef = useRef<SectionName | undefined>(undefined);
  const pageLoadRef = useRef<PageLoad | null>(null);

  useEffect(() => {
    const section = sectionForRoute(toRouteTemplate(pathname));
    if (!section || section === previousSectionRef.current) return;

    const properties: Record<string, unknown> = { section };
    if (previousSectionRef.current) {
      properties.previous_section = previousSectionRef.current;
    }
    track("section_viewed", properties);
    previousSectionRef.current = section;
  }, [pathname]);

  useEffect(() => {
    // Errores de recursos (imágenes, scripts) no traen ErrorEvent.error; se ignoran.
    const onError = (event: ErrorEvent) => {
      if (!event.error) return;
      reportFrontendError(
        "render_error",
        toRouteTemplate(window.location.pathname),
        errorNameOf(event.error),
      );
    };
    const onRejection = (event: PromiseRejectionEvent) => {
      reportFrontendError(
        "unhandled_rejection",
        toRouteTemplate(window.location.pathname),
        errorNameOf(event.reason),
      );
    };

    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);
    return () => {
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
    };
  }, []);

  useEffect(() => {
    pageLoadRef.current = {
      route: toRouteTemplate(window.location.pathname),
      sampled: Math.random() < PAGE_LOAD_SAMPLE_RATE,
      sent: false,
    };
  }, []);

  useReportWebVitals((metric) => {
    const pageLoad = pageLoadRef.current;
    if (!pageLoad || !pageLoad.sampled || pageLoad.sent) return;

    if (metric.name === "TTFB") {
      pageLoad.ttfbMs = Math.round(metric.value);
      return;
    }
    if (metric.name === "LCP") {
      pageLoad.sent = true;
      track("page_load_recorded", {
        route: pageLoad.route,
        lcp_ms: Math.round(metric.value),
        ...(pageLoad.ttfbMs !== undefined && { ttfb_ms: pageLoad.ttfbMs }),
      });
    }
  });

  return null;
}
