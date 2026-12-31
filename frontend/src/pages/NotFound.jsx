import { Link } from "react-router"

import { Button } from "@/components/ui/button"
import { usePageTitle } from "@/lib/use-page-title"

export default function NotFound() {
  usePageTitle("Page not found")

  return (
    <section className="shell flex min-h-[60svh] flex-col items-start gap-6 py-24">
      <h1>We can&rsquo;t find that page</h1>
      <p className="max-w-prose text-lg">The address may be wrong, or the page may have moved.</p>
      <Button asChild className="h-12 px-6 text-base">
        <Link to="/">Go to the home page</Link>
      </Button>
    </section>
  )
}
