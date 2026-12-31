import { useEffect, useRef, useState } from "react"
import { MicIcon, SquareIcon } from "lucide-react"
import { Link } from "react-router"

import { useApi } from "@/api"
import { useConversation } from "@/audio/use-conversation"
import { PageStatus } from "@/components/page-status"
import { Button } from "@/components/ui/button"
import { usePageTitle } from "@/lib/use-page-title"
import { cn } from "@/lib/utils"

const ERRORS = {
  "mic-blocked":
    "Your browser is blocking the microphone. Allow it for this site, using the icon next to the address, then try again.",
  "mic-missing": "We can’t find a microphone. Connect one, then try again.",
  "mic-busy": "Another app is using your microphone. Close it, then try again.",
  "mic-failed": "The microphone didn’t start. Reload the page, then try again.",
  unsupported: "This browser can’t do voice calls here. Try a recent Chrome, Safari or Edge.",
  lost: "The connection to Aria was lost. Check your internet, then try again.",
}

const ACTIVITIES = {
  listening: "Aria is listening",
  thinking: "Aria is thinking",
  speaking: "Aria is speaking. You can interrupt her",
}

const TOOLS = {
  check_availability: "Checked rooms and prices",
  create_booking: "Made the booking",
  lookup_booking: "Opened the booking",
  cancel_booking: "Checked the cancellation fee",
  search_hotel_info: "Looked up hotel facts",
  request_callback: "Saved the callback request",
}

const IDEAS = [
  "Can I bring my dog to Goa?",
  "I’d like a room in Udaipur next weekend.",
  "Which hotel is best with children?",
]

export default function Talk() {
  usePageTitle("Talk to Aria")
  const config = useApi("/api/config")
  const [mode, setMode] = useState("standard")
  const { status, activity, entries, error, slow, unheard, start, end } = useConversation()
  const messages = useRef(null)

  let warning = null
  if (unheard) {
    warning = `We can’t hear you yet. Speak up, or check that ${unheard.name ? `“${unheard.name}”` : "your microphone"} is switched on and is the one you want to use.`
  } else if (slow) {
    warning = "Your connection is slow, so your words reach Aria late. Please give her a moment."
  }

  // On a small screen, the messages can be below the part that is visible
  useEffect(() => {
    if (status !== "idle" || error) messages.current?.scrollIntoView({ block: "nearest" })
  }, [status, error, warning])

  if (!config.data) return <PageStatus error={config.error} retry={config.retry} />

  const { modes, max_minutes: maxMinutes } = config.data
  const available = modes.some((option) => option.enabled)
  const idle = status === "idle"

  let message = `Up to ${maxMinutes} minutes. Headphones work best.`
  if (!available) message = "Aria is not available right now. Please come back later."
  else if (status === "connecting") message = "Connecting. Allow the microphone if your browser asks."
  else if (activity) message = ACTIVITIES[activity]
  else if (error) message = error.message ?? ERRORS[error.code] ?? ERRORS.lost

  return (
    <div className="shell grid gap-x-16 gap-y-14 py-14 md:grid-cols-12 md:py-20">
      <section className="md:col-span-5">
        <h1>Talk to Aria</h1>
        <p className="mt-6 max-w-md text-lg">
          Our voice concierge knows the four hotels. She can check rooms, make a booking or cancel
          one.
        </p>

        <fieldset disabled={!idle} className="mt-10 max-w-md">
          <legend className="font-medium">How should she answer?</legend>
          <div className="mt-3 border-t border-foreground">
            {modes.map((option) => (
              <label
                key={option.id}
                className={cn("flex gap-4 border-b py-4", idle ? "cursor-pointer" : "opacity-60")}
              >
                <input
                  type="radio"
                  name="mode"
                  value={option.id}
                  checked={mode === option.id}
                  onChange={() => setMode(option.id)}
                  className="mt-1 size-5 shrink-0 accent-primary"
                />
                <span>
                  <span className="block font-medium">{option.name}</span>
                  <span className="text-muted-foreground">{option.description}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>

        <Button
          disabled={!available}
          variant={idle ? "default" : "outline"}
          className="mt-8 h-14 gap-3 px-7 text-lg [&_svg:not([class*='size-'])]:size-5"
          onClick={() => (idle ? start(mode) : end())}
        >
          {idle ? <MicIcon /> : <SquareIcon />}
          {idle ? "Start talking" : "End conversation"}
        </Button>
        <div ref={messages} className="max-w-md scroll-my-4 pt-4">
          <p
            role={error && idle ? "alert" : "status"}
            className={error && idle ? "text-destructive" : "text-muted-foreground"}
          >
            {message}
          </p>
          <p role="status" className="mt-2 font-medium">
            {warning}
          </p>
        </div>

        <p className="mt-8 max-w-md text-sm text-muted-foreground">
          Halvora is fictional, so please use a made-up name and phone number. Deepgram turns your
          voice into text, and Google or Groq writes the answers. We don’t keep the sound or the
          conversation, only a booking or callback request you make, and how long each answer took.{" "}
          <Link to="/dashboard" className="text-link">
            See how fast Aria answers
          </Link>
        </p>
      </section>

      <section aria-label="Conversation" className="md:sticky md:top-24 md:col-span-7 md:self-start">
        {entries.length > 0 ? <Transcript entries={entries} /> : <Ideas />}
      </section>
    </div>
  )
}

function Ideas() {
  return (
    <div className="border-t border-foreground pt-6">
      <h2 className="text-3xl md:text-4xl">You could ask</h2>
      <ul className="mt-6 space-y-4 font-serif text-2xl text-muted-foreground">
        {IDEAS.map((idea) => (
          <li key={idea}>{idea}</li>
        ))}
      </ul>
    </div>
  )
}

function Transcript({ entries }) {
  const list = useRef(null)

  // Keep the newest words in view
  useEffect(() => {
    list.current.scrollTop = list.current.scrollHeight
  }, [entries])

  return (
    <ol
      ref={list}
      tabIndex={0}
      aria-label="What was said"
      className="max-h-[70svh] space-y-6 overflow-y-auto border-t border-foreground py-6 pr-4"
    >
      {entries.map((entry) =>
        entry.who === "tool" ? (
          <li key={entry.id} className="text-sm text-muted-foreground">
            {toolLabel(entry.tool)}
          </li>
        ) : (
          <li key={entry.id}>
            <p className="text-sm text-muted-foreground">
              {entry.who === "aria" ? "Aria" : "You"}
              {entry.latency && `, answered in ${(entry.latency / 1000).toFixed(1)} s`}
              {entry.interrupted && ", interrupted"}
            </p>
            <p
              className={cn(
                "mt-1 max-w-prose wrap-anywhere",
                entry.who === "aria" ? "font-serif text-2xl leading-snug" : "text-lg",
                entry.interim && "text-muted-foreground"
              )}
            >
              {entry.text}
            </p>
          </li>
        )
      )}
    </ol>
  )
}

function toolLabel({ name, ok, status, confirmation_code: code }) {
  if (!ok) return "Tried to help, but something was missing or not possible"
  const label = status === "cancelled" ? "Cancelled the booking" : (TOOLS[name] ?? "Used a tool")
  return code ? `${label}: ${code}` : label
}
