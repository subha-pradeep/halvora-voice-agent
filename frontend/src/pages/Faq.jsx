import { combine, useApi } from "@/api"
import { HotelSearch } from "@/components/hotel-search"
import { PageStatus } from "@/components/page-status"
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion"
import { usePageTitle } from "@/lib/use-page-title"

export default function Faq() {
  usePageTitle("Questions")
  const faqs = useApi("/api/site/faqs")
  const company = useApi("/api/site/company")
  const { ready, error, retry } = combine(faqs, company)

  if (!ready) return <PageStatus error={error} retry={retry} />

  const topics = Object.entries(Object.groupBy(faqs.data, (faq) => faq.topic))

  return (
    <>
      <section className="shell py-14 md:py-20">
        <h1>Questions, answered</h1>
        <HotelSearch />
      </section>

      <div className="shell flex flex-col gap-16">
        {topics.map(([topic, items]) => (
          <section key={topic} className="grid gap-6 md:grid-cols-12">
            <h2 className="text-3xl md:col-span-4 md:text-4xl">{topic}</h2>
            <Accordion type="multiple" className="border-t border-foreground md:col-span-8">
              {items.map((faq) => (
                <AccordionItem key={faq.question} value={faq.question} className="border-b">
                  <AccordionTrigger className="py-4 text-lg font-normal">
                    {faq.question}
                  </AccordionTrigger>
                  <AccordionContent className="h-auto max-w-prose pb-5 text-base">
                    {faq.answer}
                  </AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </section>
        ))}
      </div>

      <section className="shell pt-28 md:pt-40">
        <h2>House rules</h2>
        <dl className="mt-10 grid gap-x-16 gap-y-10 md:grid-cols-2">
          {company.data.policies.map((policy) => (
            <div key={policy.id} className="border-t pt-5">
              <dt className="font-serif text-2xl">{policy.title}</dt>
              <dd className="mt-2 max-w-prose">{policy.text}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  )
}
