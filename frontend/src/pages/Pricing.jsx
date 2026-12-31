import { Link } from "react-router"

import { combine, useApi } from "@/api"
import { PageStatus } from "@/components/page-status"
import { monthDay, rupees } from "@/lib/format"
import { usePageTitle } from "@/lib/use-page-title"

// "1.25" -> "25% more"
function seasonChange(multiplier) {
  const percent = Math.round((Number(multiplier) - 1) * 100)
  return percent > 0 ? `${percent}% more` : `${-percent}% less`
}

export default function Pricing() {
  usePageTitle("Prices")
  const pricing = useApi("/api/site/pricing")
  const hotels = useApi("/api/site/hotels")
  const { ready, error, retry } = combine(pricing, hotels)

  if (!ready) return <PageStatus error={error} retry={retry} />

  const { rate_plans: plans, seasons, gst, example } = pricing.data

  return (
    <>
      <section className="shell py-14 md:py-20">
        <h1>Prices, plainly</h1>
        <p className="mt-6 max-w-prose text-lg">
          Pick a room, a rate plan and your dates. Breakfast is always included,
          and GST is added at the end.
        </p>
      </section>

      <section className="shell">
        <h2>Two rate plans</h2>
        <div className="mt-10 grid gap-10 md:grid-cols-2">
          {plans.map((plan) => (
            <div key={plan.id} className="border-t border-foreground pt-6">
              <h3>{plan.name}</h3>
              <p className="mt-2 text-lg">{plan.summary}</p>
              <p className="mt-4 max-w-prose text-muted-foreground">
                <span className="text-foreground">If you cancel:</span> {plan.cancellation}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section className="shell pt-24 md:pt-32">
        <h2>Room prices</h2>
        <p className="mt-5 max-w-prose">
          For one night on the Flexible plan, outside the seasons below, before GST.
        </p>
        <div className="mt-10 grid gap-x-16 gap-y-12 md:grid-cols-2">
          {hotels.data.map((hotel) => (
            <table key={hotel.id} className="w-full self-start">
              <caption className="border-b border-foreground pb-3 text-left font-serif text-2xl">
                <Link to={`/hotels/${hotel.id}`} className="underline-offset-4 hover:underline">
                  {hotel.name}, {hotel.city}
                </Link>
              </caption>
              <thead className="sr-only">
                <tr>
                  <th scope="col">Room</th>
                  <th scope="col">Price</th>
                </tr>
              </thead>
              <tbody>
                {hotel.rooms.map((room) => (
                  <tr key={room.id} className="border-b">
                    <th scope="row" className="py-3 text-left font-normal">{room.name}</th>
                    <td className="py-3 text-right tabular-nums">{rupees(room.base_price)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </div>
      </section>

      <section className="shell pt-28 md:pt-40">
        <h2>Seasons</h2>
        <ul className="mt-10 border-t border-foreground">
          {seasons.map((season) => (
            <li
              key={season.id}
              className="grid gap-x-8 gap-y-1 border-b py-6 md:grid-cols-[1fr_2fr_2fr_11rem] md:items-baseline"
            >
              <h3>{season.name}</h3>
              <p>{monthDay(season.start)} to {monthDay(season.end)}</p>
              <p className="text-muted-foreground">{season.description}</p>
              <p className="font-serif text-2xl md:text-right">{seasonChange(season.multiplier)}</p>
            </li>
          ))}
        </ul>
        <p className="mt-5 text-muted-foreground">
          All other nights use the normal price. If your stay crosses a season,
          each night has its own price.
        </p>
      </section>

      <section className="shell grid gap-10 pt-24 md:grid-cols-12 md:pt-32">
        <div className="md:col-span-5">
          <h2>GST</h2>
          <p className="mt-5 max-w-prose">
            GST is {gst.percent_up_to_threshold}% when the room costs up to{" "}
            {rupees(gst.threshold)} for the night, and {gst.percent_above_threshold}%
            above that. Any discount comes off first.
          </p>
        </div>
        <table className="self-start md:col-span-7">
          <caption className="pb-4 text-left">
            One night in a room at {rupees(example.base_price)}
          </caption>
          <thead>
            <tr className="border-b border-foreground text-muted-foreground">
              <th scope="col" className="py-3 text-left font-normal">Plan</th>
              <th scope="col" className="py-3 text-right font-normal">Price</th>
              <th scope="col" className="py-3 text-right font-normal">GST</th>
              <th scope="col" className="py-3 text-right font-normal">You pay</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {example.plans.map((row) => (
              <tr key={row.plan} className="border-b">
                <th scope="row" className="py-4 text-left font-normal">{row.plan}</th>
                <td className="py-4 text-right">{rupees(row.price)}</td>
                <td className="py-4 text-right">
                  {rupees(row.gst)} <span className="text-muted-foreground">({row.gst_percent}%)</span>
                </td>
                <td className="py-4 text-right font-serif text-xl">{rupees(row.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  )
}
