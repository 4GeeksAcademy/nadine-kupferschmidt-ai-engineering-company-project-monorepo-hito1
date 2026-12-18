"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";
import {
  errorNameOf,
  reportFrontendError,
  toRouteTemplate,
} from "@/services/telemetry-frontend";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const pathname = usePathname();

  useEffect(() => {
    reportFrontendError("render_error", toRouteTemplate(pathname), errorNameOf(error));
  }, [error, pathname]);

  return (
    <div className="mx-auto flex min-h-[calc(100vh-8rem)] w-full max-w-md items-center justify-center py-8">
      <section className="w-full rounded-[18px] border border-bo-border bg-bo-surface p-6 text-center shadow-sm sm:p-8">
        <h1 className="text-2xl font-semibold text-bo-text">Algo salió mal</h1>
        <p className="mt-2 text-sm text-bo-muted">
          No pudimos mostrar esta pantalla. Intentá de nuevo.
        </p>
        <button
          type="button"
          onClick={() => reset()}
          className="mt-6 inline-flex min-h-11 w-full items-center justify-center rounded-full bg-bo-accent px-5 text-sm font-medium text-bo-on-accent hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-bo-text"
        >
          Reintentar
        </button>
      </section>
    </div>
  );
}
