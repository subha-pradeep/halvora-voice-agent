import { Link } from "react-router"

import { combine, useApi } from "@/api"
import { HotelCard } from "@/components/hotel-card"
import { PageStatus } from "@/components/page-status"
import { Photo } from "@/components/photo"
import { Button } from "@/components/ui/button"
import { rupees, sentence } from "@/lib/format"
import { usePageTitle } from "@/lib/use-page-title"

// Wide and narrow cards take turns, on a 12-column grid
const CARD_WIDTHS = ["md:col-span-7", "md:col-span-5", "md:col-span-5", "md:col-span-7"]

export default function Home() {
  usePageTitle()
  const hotels = useApi("/api/site/hotels")
  const company = useApi("/api/site/company")
  const { ready, error, retry } = combine(hotels, company)

  if (!ready) return <PageStatus error={error} retry={retry} />

  const cityOf = Object.fromEntries(hotels.data.map((hotel) => [hotel.id, hotel.city]))

  return (
    <>
      <section className="shell grid items-center gap-10 py-10 md:grid-cols-12 md:py-14">
        <div className="md:col-span-5">
          <h1>{company.data.tagline}</h1>
          <p className="mt-6 max-w-md text-lg">
            Stay by the beach, the lake, the tea hills or the harbour.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-x-8 gap-y-4">
            <Button asChild className="h-12 px-6 text-base">
              <Link to="/#hotels">See the four hotels</Link>
            </Button>
            <Link to="/talk" className="text-link py-2">
              Talk to Aria, our concierge
            </Link>
          </div>
        </div>
        <Photo
          name="hero"
          eager
          sizes="(width >= 48rem) 55vw, 100vw"
          className="h-80 md:col-span-7 md:h-[min(34rem,70svh)]"
        />
      </section>

      <section id="hotels" className="shell pt-20 md:pt-28">
        <h2>Where we are</h2>
        <div className="mt-12 grid gap-x-8 gap-y-16 md:grid-cols-12">
          {hotels.data.map((hotel, index) => (
            <HotelCard key={hotel.id} hotel={hotel} className={CARD_WIDTHS[index]} />
          ))}
        </div>
      </section>

      <section id="packages" className="shell pt-28 md:pt-40">
        <h2>Something extra</h2>
        <p className="mt-5 max-w-prose">
          Add a package to a room booking. The price covers the whole stay.
        </p>
        <ul className="mt-10 border-t border-foreground">
          {company.data.packages.map((item) => (
            <li
              key={item.id}
              className="grid gap-x-8 gap-y-2 border-b py-7 md:grid-cols-[1.2fr_2fr_11rem] md:items-baseline"
            >
              <div>
                <h3>{item.name}</h3>
                <p className="text-muted-foreground">
                  {cityOf[item.hotel]}, {item.min_nights} nights or more
                </p>
              </div>
              <p>{sentence(item.includes)}</p>
              <p className="font-serif text-2xl md:text-right">{rupees(item.price)}</p>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
