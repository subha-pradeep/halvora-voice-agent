import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

import { seconds } from "@/lib/format"

export const MODES = [
  { id: "standard", name: "Standard", color: "var(--chart-standard)" },
  { id: "low", name: "Low latency", color: "var(--chart-low)" },
]

const LABEL_STYLE = { fill: "var(--foreground)", fontSize: 14 }

// Bars that compare the two modes. Each row looks like
// { name: "Typical wait", standard: 1720, low: 1350 }, in milliseconds.
export function ModeChart({ title, note, rows }) {
  return (
    <figure className="min-w-0">
      <figcaption>
        <h2 className="text-3xl md:text-4xl">{title}</h2>
        <p className="mt-3 max-w-prose text-muted-foreground">{note}</p>
        <ul aria-hidden className="mt-5 flex flex-wrap gap-x-6 gap-y-1">
          {MODES.map((mode) => (
            <li key={mode.id} className="flex items-center gap-2">
              <span className="size-3 rounded-xs" style={{ background: mode.color }} />
              {mode.name}
            </li>
          ))}
        </ul>
      </figcaption>

      <div className="mt-4">
        <ResponsiveContainer width="100%" height={rows.length * 76}>
          <BarChart
            data={rows}
            layout="vertical"
            aria-label={`Bar chart: ${title}`}
            barGap={2}
            margin={{ top: 0, right: 60, bottom: 0, left: 0 }}
          >
            <XAxis type="number" domain={[0, "dataMax"]} hide />
            <YAxis
              type="category"
              dataKey="name"
              width={112}
              tickLine={false}
              axisLine={{ stroke: "var(--border)" }}
              tick={{ ...LABEL_STYLE, textAnchor: "start", dx: -104 }}
            />
            <Tooltip content={<Details />} cursor={{ fill: "var(--secondary)" }} />
            {MODES.map((mode) => (
              <Bar
                key={mode.id}
                dataKey={mode.id}
                name={mode.name}
                fill={mode.color}
                barSize={20}
                radius={[0, 4, 4, 0]}
                isAnimationActive={false}
              >
                <LabelList dataKey={mode.id} position="right" formatter={seconds} style={LABEL_STYLE} />
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* The same numbers as a table, which is easier with a screen reader */}
      <table className="sr-only">
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">Measurement</th>
            {MODES.map((mode) => (
              <th key={mode.id} scope="col">{mode.name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name}>
              <th scope="row">{row.name}</th>
              {MODES.map((mode) => (
                <td key={mode.id}>{seconds(row[mode.id])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}

function Details({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="border bg-card px-4 py-3 text-sm shadow-sm">
      <p className="text-muted-foreground">{label}</p>
      {payload.map((bar) => (
        <p key={bar.dataKey} className="mt-1 flex items-center gap-2">
          <span className="h-0.5 w-4" style={{ background: bar.color }} />
          <span className="font-semibold">{seconds(bar.value)}</span>
          <span className="text-muted-foreground">{bar.name}</span>
        </p>
      ))}
    </div>
  )
}
