import { Button } from "@/components/ui/button"

// Shown in place of a page while its data loads, or if loading fails.
export function PageStatus({ error, retry }) {
  if (!error) {
    return (
      <p role="status" className="shell min-h-[60svh] py-24 text-muted-foreground">
        Loading…
      </p>
    )
  }

  return (
    <div role="alert" className="shell flex min-h-[60svh] flex-col items-start gap-6 py-24">
      <h1>We couldn&rsquo;t load this page</h1>
      <p className="max-w-prose text-muted-foreground">
        The connection to our server failed. Check your internet, then try
        again in a moment.
      </p>
      <Button className="h-12 px-6 text-base" onClick={retry}>
        Try again
      </Button>
    </div>
  )
}
