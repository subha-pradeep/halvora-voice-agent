import { useState } from "react"
import { Link } from "react-router"

import { useApi } from "@/api"
import { MODES, ModeChart } from "@/components/mode-chart"
import { PageStatus } from "@/components/page-status"
import { seconds } from "@/lib/format"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

const CHOICES = [
  { id: "all", label: "All answers" },
  { id: "preferred", label: "First-choice AI only" },
  { id: "fallback", label: "Backup AI only" },
]

const STAGES = [
  { id: "end_of_turn_ms", name: "End of speech" },
  { id: "llm_ttft_ms", name: "AI’s first word" },
  { id: "tts_ttfb_ms", name: "Voice’s start" },
]

const WHEN = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" })

export default function Dashboard() {
  usePageTitle("How fast Aria answers")
  const [answers, setAnswers] = useState("all")
  const { data, lastData, error, retry } = useApi(`/api/metrics?answers=${answers}`, {
    refreshSeconds: 15,
  })

  // While another choice loads, the previous numbers stay, but faded
  const shown = data ?? (error ? null : lastData)
  if (!shown) return <PageStatus error={error} retry={retry} />

  const modes = Object.fromEntries(shown.modes.map((mode) => [mode.mode, mode]))
  const hasTurns = shown.recent.length > 0

  // One row for each measurement, with a value for each mode
  const row = (name, value) => ({ name, standard: value(modes.standard), low: value(modes.low) })

  return (
    <div className="shell py-14 md:py-20">
      <h1>How fast Aria answers</h1>
      <p className="mt-6 max-w-prose text-lg">
        The time from a guest’s last sound to Aria’s first, measured in the browser during real
        conversations. Only the times are saved, never what anyone said.
      </p>

      <fieldset className="mt-10 flex flex-wrap gap-x-8 gap-y-1">
        <legend className="sr-only">Which answers to show</legend>
        {CHOICES.map((choice) => (
          <label key={choice.id} className="flex cursor-pointer items-center gap-3 py-2">
            <input
              type="radio"
              name="answers"
              checked={answers === choice.id}
              onChange={() => setAnswers(choice.id)}
              className="size-5 accent-primary"
            />
            {choice.label}
          </label>
        ))}
      </fieldset>
      <p role="status" className="text-sm text-destructive">
        {error && "We couldn’t load the newest numbers. These are from earlier."}
      </p>

      <div className={cn("mt-6 transition-opacity", !data && "opacity-50")}>
        {hasTurns ? (
          <>
            <section aria-label="Summary" className="grid gap-x-16 gap-y-10 md:grid-cols-2">
              {MODES.map((mode) => (
                <ModeSummary key={mode.id} name={mode.name} summary={modes[mode.id]} />
              ))}
            </section>

            <div className="mt-20 grid gap-x-16 gap-y-16 lg:grid-cols-2">
              <ModeChart
                title="The wait"
                note="Half of the answers came within the typical wait, and 9 out of 10 within the slow one."
                rows={[
                  row("Typical wait", (mode) => mode.median_ms),
                  row("Slow wait", (mode) => mode.p90_ms),
                ]}
              />
              <ModeChart
                title="Where the time goes"
                note="The typical time for each stage. They don’t add up to the wait, which also includes the internet and the browser."
                rows={STAGES.map((stage) => row(stage.name, (mode) => mode.stages[stage.id]))}
              />
            </div>

            <RecentTurns turns={shown.recent} />
          </>
        ) : (
          <Empty filtered={answers !== "all"} />
        )}
      </div>
    </div>
  )
}

function ModeSummary({ name, summary }) {
  const { turns, fallback_turns: backup } = summary
  return (
    <div className="border-t border-foreground pt-6">
      <h2 className="text-3xl md:text-4xl">{name}</h2>
      {turns === 0 ? (
        <p className="mt-4 text-muted-foreground">No answers measured yet.</p>
      ) : (
        <>
          <dl className="mt-5 flex flex-wrap gap-x-12 gap-y-4">
            <Figure label="Typical wait" value={seconds(summary.median_ms)} />
            <Figure label="Slow wait" value={seconds(summary.p90_ms)} />
          </dl>
          <p className="mt-4 text-muted-foreground">
            {turns === 1 ? "1 answer" : `${turns} answers`}, {backup} from the backup AI
          </p>
        </>
      )}
    </div>
  )
}

function Figure({ label, value }) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-4xl font-semibold md:text-5xl">{value}</dd>
    </div>
  )
}

function RecentTurns({ turns }) {
  return (
    <section className="mt-20">
      <h2 id="recent" className="text-3xl md:text-4xl">Newest answers</h2>
      <div
        role="region"
        aria-labelledby="recent"
        tabIndex={0}
        className="mt-6 overflow-x-auto border-t border-foreground"
      >
        <table className="w-full min-w-3xl text-left">
          <thead>
            <tr className="border-b text-sm text-muted-foreground">
              <th scope="col" className="py-3 pr-6 font-normal">When</th>
              <th scope="col" className="py-3 pr-6 font-normal">Mode</th>
              <th scope="col" className="py-3 pr-6 text-right font-normal">Wait</th>
              {STAGES.map((stage) => (
                <th key={stage.id} scope="col" className="py-3 pr-6 text-right font-normal">
                  {stage.name}
                </th>
              ))}
              <th scope="col" className="py-3 font-normal">AI</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {turns.map((turn) => (
              <tr key={turn.id} className="border-b">
                <td className="py-3 pr-6 whitespace-nowrap">{WHEN.format(new Date(turn.created_at))}</td>
                <td className="py-3 pr-6 whitespace-nowrap">
                  {MODES.find((mode) => mode.id === turn.mode).name}
                </td>
                <td className="py-3 pr-6 text-right font-semibold">{seconds(turn.voice_to_voice_ms)}</td>
                {STAGES.map((stage) => (
                  <td key={stage.id} className="py-3 pr-6 text-right">{seconds(turn[stage.id])}</td>
                ))}
                <td className="py-3">
                  {turn.llm_model}
                  {turn.fallback_used && <span className="text-muted-foreground"> (backup)</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-sm text-muted-foreground">
        A dash means that Aria began with a ready-made phrase, so there was no voice to wait for.
      </p>
    </section>
  )
}

function Empty({ filtered }) {
  return (
    <section className="border-t border-foreground pt-6">
      <h2 className="text-3xl md:text-4xl">
        {filtered ? "No answers of this kind yet" : "Nothing measured yet"}
      </h2>
      <p className="mt-4 max-w-prose">
        {filtered
          ? "Choose “All answers” to see the rest."
          : "The first numbers appear here after someone has talked to Aria."}
      </p>
      {!filtered && (
        <Link to="/talk" className="text-link mt-4 inline-block py-2">
          Talk to Aria
        </Link>
      )}
    </section>
  )
}
