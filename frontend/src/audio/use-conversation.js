import { useEffect, useReducer, useRef } from "react"

import { Call } from "@/audio/call"

const START = {
  status: "idle",
  activity: null,
  entries: [],
  error: null,
  slow: false, // the guest's words reach Aria late
  unheard: null, // { name } of a microphone that has not picked up a voice
}

function add(state, entry) {
  return [...state.entries, { id: state.entries.length, ...entry }]
}

function changeLast(entries, who, change) {
  const index = entries.findLastIndex((entry) => entry.who === who)
  return entries.map((entry, i) => (i === index ? { ...entry, ...change(entry) } : entry))
}

function reducer(state, event) {
  const last = state.entries.at(-1)

  switch (event.type) {
    case "connecting":
      return { ...START, status: "connecting" }
    case "ready":
      return { ...state, status: "live", activity: "listening" }

    case "transcript_interim":
    case "transcript_final": {
      const interim = event.type === "transcript_interim"
      if (!event.text) {
        // What sounded like a word was nothing after all
        const entries = last?.interim ? state.entries.slice(0, -1) : state.entries
        return { ...state, entries, activity: "listening" }
      }
      const words = { text: event.text, interim }
      const entries =
        last?.who === "guest" && last.interim
          ? changeLast(state.entries, "guest", () => words)
          : add(state, { who: "guest", ...words })
      return { ...state, entries, activity: interim ? "listening" : "thinking" }
    }

    case "agent_text":
      return {
        ...state,
        entries:
          last?.who === "aria" && !last.interrupted
            ? changeLast(state.entries, "aria", (entry) => ({ text: `${entry.text} ${event.text}` }))
            : add(state, { who: "aria", text: event.text }),
      }
    case "tool_call":
      return { ...state, entries: add(state, { who: "tool", tool: event }) }
    case "clear":
      return {
        ...state,
        activity: "listening",
        entries:
          last && last.who !== "guest"
            ? changeLast(state.entries, "aria", () => ({ interrupted: true }))
            : state.entries,
      }

    case "connection":
      return { ...state, slow: event.slow }
    case "microphone":
      return { ...state, unheard: event.unheard }

    case "sound":
      return state.activity === "speaking" ? state : { ...state, activity: "speaking" }
    case "silence":
      // After "Let me check that", Aria is still working on the answer
      return { ...state, activity: last?.who === "aria" ? "listening" : "thinking" }
    case "latency":
      return {
        ...state,
        entries: changeLast(state.entries, "aria", () => ({ latency: event.ms })),
      }

    case "error":
      return {
        ...state,
        status: "idle",
        activity: null,
        slow: false,
        unheard: null,
        error: { code: event.code, message: event.message },
      }
    case "ended":
      return { ...state, status: "idle", activity: null, slow: false, unheard: null }
    default:
      return state
  }
}

export function useConversation() {
  const [state, dispatch] = useReducer(reducer, START)
  const call = useRef(null)

  // Leaving the page ends the conversation and turns off the microphone
  useEffect(() => () => call.current?.end(), [])

  return {
    ...state,
    start(mode) {
      dispatch({ type: "connecting" })
      call.current = new Call(mode, dispatch)
    },
    end() {
      call.current?.end()
    },
  }
}
