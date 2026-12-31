import { Link } from "react-router"

import { Photo } from "@/components/photo"
import { lowestPrice, rupees } from "@/lib/format"
import { cn } from "@/lib/utils"

export function HotelCard({ hotel, className }) {
  return (
    <article className={cn("group relative", className)}>
      <Photo
        name={hotel.id}
        sizes="(width >= 48rem) 55vw, 100vw"
        className="h-72 md:h-96"
      />
      <div className="mt-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3>
          {/* The link covers the whole card, photo included */}
          <Link
            to={`/hotels/${hotel.id}`}
            className="underline-offset-4 group-hover:underline after:absolute after:inset-0"
          >
            {hotel.name}, {hotel.city}
          </Link>
        </h3>
        <p className="text-muted-foreground">From {rupees(lowestPrice(hotel))} a night</p>
      </div>
      <p className="mt-1 max-w-prose">{hotel.tagline}</p>
    </article>
  )
}
