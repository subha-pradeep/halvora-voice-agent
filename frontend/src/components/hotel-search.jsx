import { useEffect, useRef } from "react"
import { Link, useSearchParams } from "react-router"

import { useApi } from "@/api"
import { Button } from "@/components/ui/button"

// The search is kept in the address (?q=pool), so that the Back button and
// shared links work.
export function HotelSearch() {
  const [params, setParams] = useSearchParams()
  const query = (params.get("q") ?? "").trim()
  const input = useRef(null)

  useEffect(() => {
    input.current.value = query
  }, [query])

  function search(event) {
    event.preventDefault()
    const text = input.current.value.trim()
    setParams(text ? { q: text } : {})
  }

  function clear() {
    setParams({})
    input.current.focus()
  }

  return (
    <div className="mt-10 max-w-3xl">
      <form role="search" onSubmit={search}>
        <label htmlFor="hotel-search" className="block font-medium">
          Search our hotels, prices and house rules
        </label>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            id="hotel-search"
            ref={input}
            type="search"
            maxLength={200}
            placeholder="Can I bring my dog?"
            className="h-12 min-w-0 rounded-lg border border-input bg-card px-4 placeholder:text-muted-foreground sm:flex-1"
          />
          <Button type="submit" className="h-12 px-6 text-base">
            Search
          </Button>
        </div>
      </form>
      {query && <Results query={query} clear={clear} />}
    </div>
  )
}

function Results({ query, clear }) {
  const { data, error, retry } = useApi(`/api/kb/search?q=${encodeURIComponent(query)}`)

  let message = "Searching…"
  if (error?.status === 429) message = "That was a lot of searches. Wait a minute, then try again."
  else if (error) message = "The search didn’t work. Check your internet, then try again."
  else if (data?.results.length === 0) {
    message = `Nothing found for “${query}”. Try a simpler word, such as “pool” or “parking”.`
  } else if (data) message = `Best matches for “${query}”`

  return (
    <section aria-label="Search results" className="mt-10">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <p role="status" className="min-w-0 wrap-anywhere text-muted-foreground">
          {message}
        </p>
        <button type="button" onClick={error ? retry : clear} className="text-link cursor-pointer py-1">
          {error ? "Try again" : "Clear search"}
        </button>
      </div>
      {data?.results.length > 0 && (
        <ul className="mt-4 border-t border-foreground">
          {data.results.map((result) => (
            <li key={result.title} className="border-b py-5">
              <h2 className="text-2xl leading-snug md:text-2xl">{result.title}</h2>
              <p className="mt-2 max-w-prose">{result.text}</p>
              {result.path !== "/faq" && (
                <Link to={result.path} className="text-link mt-2 inline-block py-1">
                  See {result.source}
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
