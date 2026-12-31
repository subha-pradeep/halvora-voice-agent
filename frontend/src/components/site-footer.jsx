import { Link } from "react-router"

import { PHOTOS } from "@/photos"

const HOTELS = [
  { id: "goa", city: "Goa" },
  { id: "udaipur", city: "Udaipur" },
  { id: "munnar", city: "Munnar" },
  { id: "mumbai", city: "Mumbai" },
]

export function SiteFooter() {
  return (
    <footer className="mt-32 border-t bg-secondary">
      <div className="shell grid gap-10 py-14 md:grid-cols-[2fr_1fr_1fr]">
        <div>
          <p className="font-serif text-3xl">Halvora Hotels &amp; Retreats</p>
          <p className="mt-4 max-w-md">
            Halvora is a fictional brand, made for a portfolio project. The
            hotels do not exist and no real booking can be made here.
          </p>
        </div>
        <nav aria-label="Hotels" className="flex flex-col items-start gap-1">
          {HOTELS.map((hotel) => (
            <Link key={hotel.id} to={`/hotels/${hotel.id}`} className="py-1 underline-offset-4 hover:underline">
              {hotel.city}
            </Link>
          ))}
        </nav>
        <nav aria-label="More" className="flex flex-col items-start gap-1">
          <Link to="/pricing" className="py-1 underline-offset-4 hover:underline">Prices</Link>
          <Link to="/guide" className="py-1 underline-offset-4 hover:underline">Local guide</Link>
          <Link to="/faq" className="py-1 underline-offset-4 hover:underline">Questions</Link>
          <Link to="/about" className="py-1 underline-offset-4 hover:underline">About</Link>
          <Link to="/dashboard" className="py-1 underline-offset-4 hover:underline">How fast Aria answers</Link>
        </nav>

        <details className="border-t pt-6 text-sm md:col-span-3">
          <summary className="w-fit cursor-pointer py-1">Photo credits</summary>
          <p className="mt-3">
            Photos show the real places, not our fictional hotels. All are from
            Wikimedia Commons, resized for this site.
          </p>
          <ul className="mt-3 grid gap-x-8 gap-y-2 md:grid-cols-2">
            {Object.entries(PHOTOS).map(([name, photo]) => (
              <li key={name}>
                <a href={photo.page} className="text-link">{photo.title}</a> by{" "}
                {photo.author},{" "}
                <a href={photo.licenseUrl} className="text-link">{photo.license}</a>
              </li>
            ))}
          </ul>
        </details>
      </div>
    </footer>
  )
}
