import { useEffect } from "react"

export function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} | Halvora` : "Halvora Hotels & Retreats"
  }, [title])
}
