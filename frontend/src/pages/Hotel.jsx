import { Link, useParams } from "react-router"

import { useApi } from "@/api"
import { PageStatus } from "@/components/page-status"
import { Photo } from "@/components/photo"
import { clockTime, rupees } from "@/lib/format"
import { usePageTitle } from "@/lib/use-page-title"
import NotFound from "@/pages/NotFound"

export default function Hotel() {
  const { id } = useParams()
  const { data: hotel, error, retry } = useApi(`/api/site/hotels/${encodeURIComponent(id)}`)
  usePageTitle(hotel ? `${hotel.name}, ${hotel.city}` : "Hotel")

  if (error?.status === 404) return <NotFound />
  if (!hotel) return <PageStatus error={error} retry={retry} />

  return (
    <>
      <section className="shell grid gap-10 py-10 md:grid-cols-12 md:items-end md:py-14">
        <div className="md:col-span-7">
          <p className="text-lg text-muted-foreground">
            {hotel.city === hotel.state ? hotel.city : `${hotel.city}, ${hotel.state}`}
          </p>
          <h1 className="mt-2">{hotel.name}</h1>
        </div>
        <p className="font-serif text-2xl md:col-span-5">{hotel.tagline}</p>
        <figure className="md:col-span-12">
          <Photo name={hotel.id} eager className="h-80 md:h-[32rem]" />
          <figcaption className="mt-3 text-sm text-muted-foreground">
            A real photo of the area. The hotel is fictional.
          </figcaption>
        </figure>
      </section>

      <section className="shell grid gap-10 pt-8 md:grid-cols-12">
        <p className="max-w-prose text-lg md:col-span-7">{hotel.description}</p>
        <dl className="grid grid-cols-2 gap-6 self-start border-t border-foreground pt-5 md:col-span-4 md:col-start-9">
          <div>
            <dt className="text-muted-foreground">Check-in</dt>
            <dd className="font-serif text-2xl">from {clockTime(hotel.check_in)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Check-out</dt>
            <dd className="font-serif text-2xl">by {clockTime(hotel.check_out)}</dd>
          </div>
        </dl>
      </section>

      <section className="shell pt-24 md:pt-32">
        <h2>Rooms</h2>
        <ul className="mt-10 border-t border-foreground">
          {hotel.rooms.map((room) => (
            <li
              key={room.id}
              className="grid gap-x-8 gap-y-2 border-b py-7 md:grid-cols-[1.2fr_2fr_11rem] md:items-baseline"
            >
              <div>
                <h3>{room.name}</h3>
                <p className="text-muted-foreground">Up to {room.max_guests} guests</p>
              </div>
              <p className="max-w-prose">{room.description}</p>
              <p className="md:text-right">
                <span className="font-serif text-2xl">{rupees(room.base_price)}</span> a night
              </p>
            </li>
          ))}
        </ul>
        <p className="mt-5 text-muted-foreground">
          Breakfast is included. GST is extra, and prices change with the season.{" "}
          <Link to="/pricing" className="text-link">See how prices work</Link>
        </p>
      </section>

      <section className="shell grid gap-16 pt-24 md:grid-cols-12 md:pt-32">
        <div className="md:col-span-7">
          <h2>Food and drink</h2>
          {hotel.dining.map((place) => (
            <div key={place.name} className="mt-8 max-w-prose">
              <h3>{place.name}</h3>
              <p className="text-muted-foreground">
                {place.cuisine}, {place.hours}
              </p>
              <p className="mt-2">{place.description}</p>
            </div>
          ))}
        </div>
        <div className="md:col-span-5">
          <h2>At the hotel</h2>
          <ul className="mt-8 border-t">
            {hotel.amenities.map((amenity) => (
              <li key={amenity} className="border-b py-3">{amenity}</li>
            ))}
          </ul>
        </div>
      </section>

      <p className="shell pt-20 text-lg">
        <Link to={`/guide#${hotel.id}`} className="text-link inline-block py-2">
          What to see around {hotel.city}
        </Link>
      </p>
    </>
  )
}
