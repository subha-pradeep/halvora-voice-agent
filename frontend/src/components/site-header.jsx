import { useState } from "react"
import { MenuIcon, XIcon } from "lucide-react"
import { Link, NavLink } from "react-router"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

const LINKS = [
  { to: "/pricing", label: "Prices" },
  { to: "/guide", label: "Local guide" },
  { to: "/faq", label: "Questions" },
  { to: "/about", label: "About" },
  { to: "/talk", label: "Talk to Aria" },
]

function linkStyle({ isActive }) {
  return cn(
    "py-3 underline-offset-8 hover:underline md:py-2",
    isActive && "underline decoration-primary decoration-2"
  )
}

export function SiteHeader() {
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)

  return (
    <header
      className="sticky top-0 z-20 border-b bg-background"
      onKeyDown={(event) => event.key === "Escape" && close()}
    >
      <div className="shell flex flex-wrap items-center justify-between">
        <Link to="/" onClick={close} className="py-4 font-serif text-2xl md:text-3xl">
          Halvora
        </Link>

        <Button
          variant="ghost"
          className="size-11 md:hidden"
          aria-expanded={open}
          aria-controls="site-menu"
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen(!open)}
        >
          {open ? <XIcon className="size-6" /> : <MenuIcon className="size-6" />}
        </Button>

        <nav
          id="site-menu"
          aria-label="Main"
          className={cn(
            "w-full flex-col pb-4 md:flex md:w-auto md:flex-row md:gap-8 md:pb-0",
            open ? "flex" : "hidden"
          )}
        >
          <Link to="/#hotels" onClick={close} className={linkStyle({ isActive: false })}>
            Hotels
          </Link>
          {LINKS.map((link) => (
            <NavLink key={link.to} to={link.to} onClick={close} className={linkStyle}>
              {link.label}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  )
}
