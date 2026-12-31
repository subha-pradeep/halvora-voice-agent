import { useState } from "react"

import { Button } from "@/components/ui/button"

// Temporary page that shows React, Tailwind and shadcn/ui working together.
export default function App() {
  const [clicks, setClicks] = useState(0)

  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-6 p-6 text-center">
      <h1 className="text-3xl font-semibold">Halvora Hotels &amp; Retreats</h1>
      <p className="max-w-md text-muted-foreground">
        The website is being built. Halvora is a fictional hotel group, made
        for a portfolio project.
      </p>
      <Button onClick={() => setClicks(clicks + 1)}>
        Button clicks: {clicks}
      </Button>
    </main>
  )
}
