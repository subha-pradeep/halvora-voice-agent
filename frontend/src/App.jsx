import { lazy, Suspense, useEffect, useRef } from "react"
import { BrowserRouter, Route, Routes, useLocation } from "react-router"

import { PageStatus } from "@/components/page-status"
import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"
import About from "@/pages/About"
import Faq from "@/pages/Faq"
import Guide from "@/pages/Guide"
import Home from "@/pages/Home"
import Hotel from "@/pages/Hotel"
import NotFound from "@/pages/NotFound"
import Pricing from "@/pages/Pricing"
import Talk from "@/pages/Talk"

// Loaded only when opened, because the chart library is large
const Dashboard = lazy(() => import("@/pages/Dashboard"))

function Page() {
  const { pathname, hash } = useLocation()
  const main = useRef(null)
  const lastPath = useRef(pathname)

  useEffect(() => {
    // Changing page doesn't reload the browser, so we move to the top and
    // move the keyboard and screen reader focus ourselves.
    if (lastPath.current !== pathname) {
      lastPath.current = pathname
      window.scrollTo(0, 0)
      main.current.focus({ preventScroll: true })
    }
    if (!hash) return

    // The section only exists once the page's data has loaded, so wait for it
    const id = decodeURIComponent(hash.slice(1))
    const scroll = () => {
      const target = document.getElementById(id)
      target?.scrollIntoView()
      return Boolean(target)
    }
    if (scroll()) return
    const observer = new MutationObserver(() => scroll() && observer.disconnect())
    observer.observe(main.current, { childList: true, subtree: true })
    return () => observer.disconnect()
  }, [pathname, hash])

  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-30 focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>
      <SiteHeader />
      <main id="main" ref={main} tabIndex={-1} className="outline-none">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/hotels/:id" element={<Hotel />} />
          <Route path="/pricing" element={<Pricing />} />
          <Route path="/guide" element={<Guide />} />
          <Route path="/faq" element={<Faq />} />
          <Route path="/about" element={<About />} />
          <Route path="/talk" element={<Talk />} />
          <Route
            path="/dashboard"
            element={
              <Suspense fallback={<PageStatus />}>
                <Dashboard />
              </Suspense>
            }
          />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <SiteFooter />
    </>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Page />
    </BrowserRouter>
  )
}
