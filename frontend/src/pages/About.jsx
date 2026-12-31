import { useApi } from "@/api"
import { PageStatus } from "@/components/page-status"
import { usePageTitle } from "@/lib/use-page-title"

export default function About() {
  usePageTitle("About")
  const { data: company, error, retry } = useApi("/api/site/company")

  if (!company) return <PageStatus error={error} retry={retry} />

  const { loyalty } = company

  return (
    <>
      <section className="shell grid gap-10 py-14 md:grid-cols-12 md:py-20">
        <h1 className="md:col-span-8">Small hotels that belong where they are</h1>
        <div className="space-y-5 text-lg md:col-span-7">
          {company.about.map((paragraph) => (
            <p key={paragraph} className="max-w-prose">{paragraph}</p>
          ))}
        </div>
        <aside className="self-start border-t border-primary pt-5 md:col-span-4 md:col-start-9">
          <h2 className="text-2xl md:text-2xl">This is not a real company</h2>
          <p className="mt-3">{company.disclaimer}</p>
          <p className="mt-3">The towns, sights and photographs are real.</p>
        </aside>
      </section>

      <section className="shell pt-16 md:pt-24">
        <h2>{loyalty.name}</h2>
        <p className="mt-5 max-w-prose">{loyalty.summary}</p>
        <div className="mt-10 grid gap-10 md:grid-cols-3">
          {loyalty.tiers.map((tier) => (
            <div key={tier.name} className="border-t border-foreground pt-5">
              <h3>{tier.name}</h3>
              <p className="text-muted-foreground">{tier.nights}</p>
              <ul className="mt-4 space-y-2">
                {tier.benefits.map((benefit) => (
                  <li key={benefit}>{benefit}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section className="shell pt-24 md:pt-32">
        <h2>Write to us</h2>
        <p className="mt-5 max-w-prose text-lg">
          {company.email}
          <span className="mt-1 block text-base text-muted-foreground">
            An example address, so messages to it won&rsquo;t arrive.
          </span>
        </p>
      </section>
    </>
  )
}
