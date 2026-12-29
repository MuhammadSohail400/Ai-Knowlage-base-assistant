import { ArrowUpRight, Database, Server } from "lucide-react";

import { API_BASE_URL } from "@/lib/api-client";

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-6 py-16 sm:px-10">
      <header className="mb-16">
        <p className="mb-4 text-sm font-semibold tracking-[0.2em] text-muted-foreground uppercase">
          KnowledgeAI
        </p>
        <h1 className="max-w-3xl text-4xl font-semibold tracking-tight sm:text-6xl">
          A foundation for company knowledge.
        </h1>
        <p className="mt-6 max-w-2xl text-lg leading-8 text-muted-foreground">
          The application foundation is running. Workspace, document, and
          retrieval features will be added in later implementation phases.
        </p>
      </header>

      <section aria-labelledby="services-title">
        <h2 id="services-title" className="mb-5 text-sm font-semibold">
          Foundation services
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <article className="rounded-xl border bg-card p-6">
            <div className="mb-4 flex items-center gap-3">
              <span className="rounded-lg bg-muted p-2">
                <Server aria-hidden="true" className="size-5" />
              </span>
              <h3 className="font-medium">FastAPI backend</h3>
            </div>
            <p className="mb-5 text-sm text-muted-foreground">
              Liveness and dependency readiness endpoints are available.
            </p>
            <a
              className="inline-flex h-9 items-center justify-center gap-2 rounded-lg border bg-background px-4 text-sm font-medium transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              href={`${API_BASE_URL}/health/live`}
            >
              Check API liveness
              <ArrowUpRight aria-hidden="true" className="size-4" />
            </a>
          </article>

          <article className="rounded-xl border bg-card p-6">
            <div className="mb-4 flex items-center gap-3">
              <span className="rounded-lg bg-muted p-2">
                <Database aria-hidden="true" className="size-5" />
              </span>
              <h3 className="font-medium">PostgreSQL</h3>
            </div>
            <p className="mb-5 text-sm text-muted-foreground">
              Readiness verifies that the API can execute a database query.
            </p>
            <a
              className="inline-flex h-9 items-center justify-center gap-2 rounded-lg border bg-background px-4 text-sm font-medium transition-colors hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              href={`${API_BASE_URL}/health/ready`}
            >
              Check service readiness
              <ArrowUpRight aria-hidden="true" className="size-4" />
            </a>
          </article>
        </div>
      </section>
    </main>
  );
}
