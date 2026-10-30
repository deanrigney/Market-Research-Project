import { useEffect, useMemo, useRef, useState } from 'react'
import { AreaSeries, createChart } from 'lightweight-charts'
import { fetchHistory } from '../api'
import { percent, perShare } from '../format'

const RANGES = [
  { id: '1M', months: 1 },
  { id: '3M', months: 3 },
  { id: '6M', months: 6 },
  { id: 'YTD' },
  { id: '1Y', months: 12 },
  { id: '5Y', months: 60 },
]

// Colors come from the tokens in index.css, so the chart matches the rest of the page.
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

// The first date a range covers, counted back from the last trading day we have.
// "YTD" (year to date) starts on January 1 of that year.
function rangeStart(lastDate, range) {
  if (range.id === 'YTD') return `${lastDate.slice(0, 4)}-01-01`
  const date = new Date(`${lastDate}T00:00:00Z`)
  date.setUTCMonth(date.getUTCMonth() - range.months)
  return date.toISOString().slice(0, 10)
}

// The chart reports dates either as "2026-10-29" or as {year, month, day}; make both "2026-10-29".
function isoDate(time) {
  if (typeof time === 'string') return time
  const pad = (n) => String(n).padStart(2, '0')
  return `${time.year}-${pad(time.month)}-${pad(time.day)}`
}

// "2026-10-29" -> "Oct 29, 2026"
function longDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// Daily closing prices with range buttons (1M ... 5Y) and a crosshair that shows date and price.
export default function PriceChart({ ticker }) {
  const [answer, setAnswer] = useState(null) // {ticker, history} or {ticker, error}
  const [rangeId, setRangeId] = useState('1Y')
  const [hovered, setHovered] = useState(null) // {date, close} under the crosshair, or null
  const boxRef = useRef(null) // the <div> the chart draws into
  const seriesRef = useRef(null)
  const chartRef = useRef(null)

  // Load ~5 years of daily prices once per ticker (same cancel pattern as everywhere else).
  useEffect(() => {
    const controller = new AbortController()
    fetchHistory(ticker, controller.signal)
      .then((history) => setAnswer({ ticker, history }))
      .catch((err) => {
        if (err.name !== 'AbortError') setAnswer({ ticker, error: err })
      })
    return () => controller.abort()
  }, [ticker])

  const history = answer?.ticker === ticker ? answer.history : null
  const error = answer?.ticker === ticker ? answer.error : null

  // The days inside the chosen range, as the chart wants them: {time, value}.
  const points = useMemo(() => {
    if (!history) return []
    const range = RANGES.find((r) => r.id === rangeId)
    const start = rangeStart(history.last_date, range)
    return history.prices.filter((day) => day.date >= start).map((day) => ({ time: day.date, value: day.close }))
  }, [history, rangeId])

  // Change over the range: last close vs. the first close in the range.
  const first = points[0]?.value
  const last = points.at(-1)?.value
  const change = points.length > 1 ? last - first : null
  const up = change === null || change >= 0

  // Create the chart once the data has arrived; remove it when the page goes away.
  // The chart library draws on a <canvas> itself, outside React, so we hold on to it in refs.
  const ready = history !== null
  useEffect(() => {
    if (!ready) return
    const chart = createChart(boxRef.current, {
      autoSize: true, // follow the box's size, so it fits a laptop or a phone
      layout: {
        background: { color: 'transparent' },
        textColor: css('--color-muted'),
        fontFamily: css('--font-sans'),
        attributionLogo: true, // TradingView's logo + link, which its license asks for
      },
      grid: { vertLines: { visible: false }, horzLines: { color: 'rgba(187, 196, 202, 0.07)' } },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false },
      crosshair: {
        vertLine: { color: 'rgba(187, 196, 202, 0.4)', labelBackgroundColor: css('--color-surface-2') },
        horzLine: { color: 'rgba(187, 196, 202, 0.4)', labelBackgroundColor: css('--color-surface-2') },
      },
      // The range buttons choose what's shown, so dragging and zooming are off.
      // That also stops the chart from grabbing the page's scroll on a phone.
      handleScroll: false,
      handleScale: false,
    })
    seriesRef.current = chart.addSeries(AreaSeries, { lineWidth: 2, priceLineVisible: false })
    chartRef.current = chart

    // Crosshair moved: remember the day under it (or nothing, when the pointer leaves the chart).
    chart.subscribeCrosshairMove((param) => {
      const point = param.time ? param.seriesData.get(seriesRef.current) : null
      setHovered(point ? { date: isoDate(param.time), close: point.value } : null)
    })

    return () => {
      chart.remove()
      chartRef.current = null
      seriesRef.current = null
    }
  }, [ready])

  // Draw the chosen range, green if the price rose over it and red if it fell.
  useEffect(() => {
    if (!seriesRef.current) return
    const color = css(up ? '--color-up' : '--color-down')
    seriesRef.current.applyOptions({
      lineColor: color,
      topColor: `${color}40`, // the same color at 25% opacity, fading to nothing at the bottom
      bottomColor: `${color}00`,
    })
    seriesRef.current.setData(points)
    chartRef.current.timeScale().fitContent()
  }, [points, up])

  if (error) return <p className="text-sm text-neutral-300">{error.message}</p>

  // What the line above the chart shows: the day under the crosshair, or the latest day.
  // The change is from the first day of the range to that day, so hovering shows "+$5.98 since Sep 29".
  const shown = hovered ?? (points.length ? { date: points.at(-1).time, close: last } : null)
  const shownChange = shown && points.length > 1 ? shown.close - first : null
  const shownUp = shownChange === null || shownChange >= 0
  const period = hovered ? `since ${longDate(points[0].time)}` : rangeId === 'YTD' ? 'year to date' : `over ${rangeId}`

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div aria-live="polite">
          {shown ? (
            <>
              <div className="text-2xl font-semibold tracking-tight tabular-nums">{perShare(shown.close)}</div>
              <div className="text-sm text-muted tabular-nums">
                {longDate(shown.date)}
                {shownChange !== null && (
                  <span className={`ml-2 ${shownUp ? 'text-up' : 'text-down'}`}>
                    {shownUp ? '+' : '−'}{perShare(Math.abs(shownChange))} ({shownUp ? '+' : '−'}
                    {percent(Math.abs(shownChange / first), 2)}) {period}
                  </span>
                )}
              </div>
            </>
          ) : (
            <>
              <div className="skeleton h-7 w-28" />
              <div className="skeleton mt-1 h-4 w-52" />
            </>
          )}
        </div>

        <div role="group" aria-label="Chart range" className="flex rounded-full border border-line bg-surface-2/40 p-0.5 text-sm">
          {RANGES.map(({ id }) => (
            <button
              key={id}
              type="button"
              onClick={() => setRangeId(id)}
              aria-pressed={rangeId === id}
              className={`rounded-full px-2.5 py-1 tabular-nums transition sm:px-3 ${
                rangeId === id ? 'bg-surface-2 text-neutral-100' : 'text-muted hover:text-neutral-200'
              }`}
            >
              {id}
            </button>
          ))}
        </div>
      </div>

      {/* The chart draws itself into this box. */}
      <div ref={boxRef} className={`mt-4 h-64 sm:h-80 ${ready ? '' : 'skeleton'}`} aria-label={`${ticker} price chart`} role="img" />

      {history && (
        <p className="mt-3 text-xs text-muted">
          Daily closing prices from {longDate(history.first_date)} to {longDate(history.last_date)}. {history.source}.
        </p>
      )}
    </div>
  )
}
