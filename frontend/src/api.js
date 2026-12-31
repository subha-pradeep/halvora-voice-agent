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

// Loads data for a page. `data` stays null until it arrives.
export function useApi(path) {
  const [result, setResult] = useState({ path, data: null, error: null })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    // Cancels the request if the visitor leaves the page first
    const controller = new AbortController()

    getJson(path, { signal: controller.signal })
      .then((data) => setResult({ path, data, error: null }))
      .catch((error) => {
        if (!controller.signal.aborted) {
          setResult({ path, data: null, error })
        }
      })

    return () => controller.abort()
  }, [path, attempt])

  function retry() {
    setResult({ path, data: null, error: null })
    setAttempt((n) => n + 1)
  }

  // After the path changes, don't show the previous page's data
  const isCurrent = result.path === path
  return {
    data: isCurrent ? result.data : null,
    error: isCurrent ? result.error : null,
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
