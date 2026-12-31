import { Link } from "react-router"

import { useApi } from "@/api"
import { PageStatus } from "@/components/page-status"
import { Photo } from "@/components/photo"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

export default function Guide() {
  usePageTitle("Local guide")
  const { data: cities, error, retry } = useApi("/api/site/guide")

  if (!cities) return <PageStatus error={error} retry={retry} />

  return (
    <>
      <section className="shell py-14 md:py-20">
        <h1>Out of the door</h1>
        <p className="mt-6 max-w-prose text-lg">
          When to come, how to arrive, and three places worth your time in each
          town.
        </p>
      </section>

      <div className="shell flex flex-col gap-24 md:gap-32">
        {cities.map((city, index) => (
          <section key={city.hotel} id={city.hotel} className="grid gap-10 md:grid-cols-12">
            <Photo
              name={`${city.hotel}-guide`}
              sizes="(width >= 48rem) 45vw, 100vw"
              className={cn("h-72 md:col-span-6 md:h-full md:max-h-[36rem]", index % 2 === 1 && "md:order-last")}
            />
            <div className="md:col-span-6">
              <h2>{city.city}</h2>
              <p className="mt-4 max-w-prose text-lg">{city.intro}</p>
              <dl className="mt-6 grid max-w-prose gap-3">
                <div>
                  <dt className="text-muted-foreground">Best time</dt>
                  <dd>{city.best_time}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Getting there</dt>
                  <dd>{city.getting_there}</dd>
                </div>
              </dl>
              <ul className="mt-8 border-t border-foreground">
                {city.places.map((place) => (
                  <li key={place.name} className="border-b py-4">
                    <h3 className="text-xl">{place.name}</h3>
                    <p className="text-muted-foreground">{place.note}</p>
                  </li>
                ))}
              </ul>
              <p className="mt-6">
                <Link to={`/hotels/${city.hotel}`} className="text-link inline-block py-2">
                  Our hotel in {city.city}
                </Link>
              </p>
            </div>
          </section>
        ))}
      </div>
    </>
  )
}
