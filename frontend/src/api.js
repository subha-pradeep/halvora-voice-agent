import { useEffect, useState } from "react"

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

export async function getJson(path, options) {
  const response = await fetch(path, options)
  if (!response.ok) {
    throw new ApiError(`Request failed: ${path}`, response.status)
  }
  return response.json()
}

// Saves how long one answer took. A call must never stop because this failed.
export function saveMetric(metric) {
  fetch("/api/metrics", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(metric),
    keepalive: true, // finishes even if the visitor closes the page
  }).catch(() => {})
}

// Loads data for a page. `data` stays null until it arrives.
// With `refreshSeconds`, it is loaded again and again while the page is visible.
export function useApi(path, { refreshSeconds } = {}) {
  const [result, setResult] = useState({ path, data: null, error: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    // Cancels the request if the visitor leaves the page first
    const controller = new AbortController()

    getJson(path, { signal: controller.signal })
      .then((data) => setResult({ path, data, error: null }))
      .catch((error) => {
        if (controller.signal.aborted) return
        // If only a refresh failed, keep the numbers we already have
        setResult((old) => ({ path, data: old.path === path ? old.data : null, error }))
      })

    return () => controller.abort()
  }, [path, attempt])

  useEffect(() => {
    if (!refreshSeconds) return
    const refresh = () => document.hidden || setAttempt((n) => n + 1)
    const timer = setInterval(refresh, refreshSeconds * 1000)
    return () => clearInterval(timer)
  }, [refreshSeconds])

  function retry() {
    setResult({ path, data: null, error: null })
    setAttempt((n) => n + 1)
  }

  // After the path changes, don't show the previous page's data
  const isCurrent = result.path === path
  return {
    data: isCurrent ? result.data : null,
    error: isCurrent ? result.error : null,
    lastData: result.data, // may still be the previous path's
    retry,
  }
}

// Treats several useApi results as one, for pages that need them all.
export function combine(...requests) {
  const failed = requests.filter((request) => request.error)
  return {
    ready: requests.every((request) => request.data),
    error: failed[0]?.error ?? null,
    retry: () => failed.forEach((request) => request.retry()),
  }
}
