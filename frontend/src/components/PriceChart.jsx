import { useEffect, useMemo, useRef, useState } from 'react'
import { AreaSeries, createChart, createSeriesMarkers } from 'lightweight-charts'
import { fetchEvents, fetchHistory } from '../api'
import { percent, perShare } from '../format'

const RANGES = [
  { id: '1W', days: 7 },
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
  if (range.days) date.setUTCDate(date.getUTCDate() - range.days)
  else date.setUTCMonth(date.getUTCMonth() - range.months)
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

// What an event is, in words: "Earnings release for the quarter ended Oct 2, 2026".
function eventLabel(event) {
  const period = event.period_end
    ? ` for the ${event.period_form === '10-K' ? 'fiscal year' : 'quarter'} ended ${longDate(event.period_end)}`
    : ''
  if (event.type === 'earnings') return `Earnings release${period}`
  return `${event.type === 'annual_report' ? 'Annual report (10-K)' : 'Quarterly report (10-Q)'}${period}`
}

// Daily closing prices with range buttons (1M ... 5Y) and a crosshair that shows date and price.
export default function PriceChart({ ticker }) {
  const [answer, setAnswer] = useState(null) // {ticker, history} or {ticker, error}
  const [rangeId, setRangeId] = useState('1Y')
  const [hovered, setHovered] = useState(null) // {date, close} under the crosshair, or null
  const boxRef = useRef(null) // the <div> the chart draws into
  const seriesRef = useRef(null)
  const chartRef = useRef(null)
  const markersRef = useRef(null) // the markers layer on top of the line
  const eventsByIdRef = useRef(new Map()) // marker id -> event, so a click on a marker can open its filing
  const [eventsAnswer, setEventsAnswer] = useState(null) // {ticker, data} or {ticker, error}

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

  // Earnings and report dates come separately, so the chart doesn't wait for them (or break without them).
  useEffect(() => {
    const controller = new AbortController()
    fetchEvents(ticker, controller.signal)
      .then((data) => setEventsAnswer({ ticker, data }))
      .catch((err) => {
        if (err.name !== 'AbortError') setEventsAnswer({ ticker, error: err })
      })
    return () => controller.abort()
  }, [ticker])
  const events = eventsAnswer?.ticker === ticker ? eventsAnswer.data?.events ?? [] : []
  const eventsError = eventsAnswer?.ticker === ticker ? eventsAnswer.error : null

  const history = answer?.ticker === ticker ? answer.history : null
  const error = answer?.ticker === ticker ? answer.error : null

  // The days inside the chosen range, as the chart wants them: {time, value}.
  const points = useMemo(() => {
    if (!history) return []
    const range = RANGES.find((r) => r.id === rangeId)
    const start = rangeStart(history.last_date, range)
    return history.prices.filter((day) => day.date >= start).map((day) => ({ time: day.date, value: day.close }))
  }, [history, rangeId])

  // Put each event on a trading day in the range. Something filed on a weekend or holiday goes on
  // the next trading day, when the market could first react to it.
  const eventsByDay = useMemo(() => {
    const byDay = new Map()
    if (!points.length) return byDay
    let i = 0
    for (const event of events) { // events come oldest first, like the points
      if (event.date < points[0].time || event.date > points.at(-1).time) continue
      while (points[i].time < event.date) i++
      const day = points[i].time
      byDay.set(day, [...(byDay.get(day) ?? []), event])
    }
    return byDay
  }, [events, points])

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
    markersRef.current = createSeriesMarkers(seriesRef.current, [])
    chartRef.current = chart

    // Clicking a marker opens its filing on EDGAR in a new tab.
    chart.subscribeClick((param) => {
      const event = eventsByIdRef.current.get(param.hoveredObjectId)
      if (event) window.open(event.url, '_blank', 'noopener')
    })

    // Crosshair moved: remember the day under it (or nothing, when the pointer leaves the chart).
    chart.subscribeCrosshairMove((param) => {
      const point = param.time ? param.seriesData.get(seriesRef.current) : null
      setHovered(point ? { date: isoDate(param.time), close: point.value } : null)
    })

    return () => {
      chart.remove()
      chartRef.current = null
      seriesRef.current = null
      markersRef.current = null
    }
  }, [ready])

  // Markers: a blue "E" above the line for each earnings release, a small silver dot below it for each 10-Q/10-K.
  useEffect(() => {
    if (!markersRef.current) return
    const blue = css('--color-blue-light')
    const silver = css('--color-silver')
    const markers = []
    const byId = new Map()
    for (const [day, dayEvents] of eventsByDay) {
      for (const event of dayEvents) {
        const id = `${event.form}-${event.date}-${event.url}`
        byId.set(id, event)
        markers.push(event.type === 'earnings'
          ? { id, time: day, position: 'aboveBar', shape: 'circle', color: blue, text: 'E', size: 1 }
          : { id, time: day, position: 'belowBar', shape: 'circle', color: silver, size: 0.5 })
      }
    }
    eventsByIdRef.current = byId
    markersRef.current.setMarkers(markers)
  }, [eventsByDay, ready])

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
  const hoveredEvents = hovered ? eventsByDay.get(hovered.date) ?? [] : []
  const latestEarnings = events.findLast((e) => e.type === 'earnings')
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
              {/* On a day with an earnings release or report, say what it was. */}
              {hoveredEvents.map((event) => (
                <div key={event.url} className="text-sm text-blue-light">
                  {eventLabel(event)}
                  {event.date !== hovered.date && ` (filed ${longDate(event.date)})`}
                </div>
              ))}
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
        <div className="mt-3 space-y-1 text-xs text-muted">
          <p>
            Daily closing prices from {longDate(history.first_date)} to {longDate(history.last_date)}. {history.source}.
          </p>
          {eventsError ? (
            <p>Earnings dates unavailable: {eventsError.message}</p>
          ) : events.length > 0 && (
            <p>
              <span className="font-semibold text-blue-light">E</span> = earnings release (8-K),{' '}
              <span className="text-silver">●</span> = quarterly or annual report (10-Q, 10-K), from SEC EDGAR.
              Hover a day for details; click a marker to open the filing.
              {latestEarnings && (
                <>
                  {' '}Latest:{' '}
                  <a href={latestEarnings.url} target="_blank" rel="noreferrer" className="text-blue-light underline-offset-2 hover:underline">
                    {longDate(latestEarnings.date)} earnings release
                  </a>
                  .
                </>
              )}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
