import { useEffect, useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { fetchModel } from '../api'
import Assumptions from './Assumptions'
import { Card, Reveal } from './Card'
import HistoryTable from './HistoryTable'
import ResultCard from './ResultCard'
import SensitivityTable from './SensitivityTable'
import Walkthrough from './Walkthrough'
import Warnings from './Warnings'

const EDIT_DELAY_MS = 500 // wait this long after you stop typing before recalculating

// The Model Builder for one company.
// Your edits (drafts) and typed price live in StockPage, one level up, so they survive switching
// to the Overview tab and back. A new company gets a new StockPage, so it starts fresh.
// onResult tells App about each answer, so the Methodology page can describe the last company.
export default function ValuationTab({ ticker, drafts, setDrafts, manualPrice, setManualPrice, onResult }) {
  const [priceText, setPriceText] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [answeredKey, setAnsweredKey] = useState(null) // the inputs the latest answer was for

  // Turn typed percentages into the decimals the backend wants: {"discount_rate": "8.5"} -> 0.085.
  // Half-typed values like "-" or "" are skipped. Saved as text so React can tell when it really changed.
  const overridesKey = useMemo(() => {
    const overrides = {}
    for (const [name, text] of Object.entries(drafts)) {
      const number = Number.parseFloat(text)
      if (Number.isFinite(number)) overrides[name] = number / 100
    }
    return JSON.stringify(overrides)
  }, [drafts])

  // Loading = the current inputs don't have an answer yet.
  const requestKey = `${overridesKey}|${manualPrice}`
  const loading = answeredKey !== requestKey

  // Run the model when the tab opens, and again whenever your edits or the typed price change.
  useEffect(() => {
    const overrides = JSON.parse(overridesKey)
    const isEdit = Object.keys(overrides).length > 0

    // AbortController is a "cancel button" for one request.
    const controller = new AbortController()

    // Debounce: wait a moment after an edit so we don't send a request per keystroke.
    const timer = setTimeout(() => {
      fetchModel({ ticker, overrides, price: manualPrice }, controller.signal)
        .then((body) => {
          setResult(body)
          setError(null)
          setAnsweredKey(requestKey)
          onResult(body)
        })
        .catch((err) => {
          if (err.name === 'AbortError') return // cancelled on purpose
          setError(err)
          setAnsweredKey(requestKey)
        })
    }, isEdit ? EDIT_DELAY_MS : 0)

    // Cleanup runs before the next run (or when the tab closes): cancel the old timer and request,
    // so an older, slower answer can never overwrite a newer one.
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [ticker, overridesKey, manualPrice, requestKey, onResult])

  function changeDraft(name, text) {
    setDrafts((current) => {
      const next = { ...current }
      if (text === null) delete next[name]
      else next[name] = text
      return next
    })
  }

  function submitPrice(event) {
    event.preventDefault()
    const price = Number.parseFloat(priceText)
    if (Number.isFinite(price) && price > 0) setManualPrice(price)
  }

  return (
    <div className="space-y-6">
      <AnimatePresence mode="wait">
        {error && (
          <Reveal key={`error-${error.message}`}>
            <section className="rounded-2xl border border-down/20 bg-down/[0.05] p-5 sm:p-6">
              <p className="text-red-200">{error.message}</p>
              {error.code === 'price_unavailable' && (
                <form onSubmit={submitPrice} className="mt-4 flex flex-wrap items-center gap-2">
                  <label htmlFor="price" className="text-sm text-neutral-300">Share price ($)</label>
                  <input
                    id="price"
                    type="number"
                    step="0.01"
                    min="0"
                    inputMode="decimal"
                    value={priceText}
                    onChange={(event) => setPriceText(event.target.value)}
                    className="w-28 rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-right tabular-nums outline-none focus:border-blue-light/60"
                  />
                  <button type="submit" className="rounded-full bg-blue px-4 py-1.5 text-sm font-medium text-white transition hover:brightness-110">
                    Use price
                  </button>
                </form>
              )}
            </section>
          </Reveal>
        )}
      </AnimatePresence>

      <AnimatePresence mode="wait">
        {result ? (
          <Reveal key="result">
            <motion.div animate={{ opacity: loading ? 0.65 : 1 }} transition={{ duration: 0.2 }} className="space-y-6">
              <ResultCard price={result.price} valuation={result.valuation} updating={loading} />
              <Warnings industryWarning={result.industry_warning} warnings={result.warnings} />
              <Assumptions assumptions={result.assumptions} drafts={drafts} onDraftChange={changeDraft} />
              <SensitivityTable sensitivity={result.sensitivity} price={result.valuation.price} />
              <Walkthrough result={result} />
              <HistoryTable history={result.history} cik={result.company.cik} fcfNote={result.history_fcf_note} />
              <section className="px-1 text-sm text-muted">
                <h2 className="font-medium text-neutral-300">Limitations</h2>
                <ul className="mt-1 list-disc space-y-0.5 pl-5">
                  {result.notes.map((note) => <li key={note}>{note}</li>)}
                </ul>
              </section>
            </motion.div>
          </Reveal>
        ) : loading ? (
          <Reveal key="loading">
            <LoadingCard ticker={ticker} />
          </Reveal>
        ) : null}
      </AnimatePresence>
    </div>
  )
}

// Grey shimmering blocks in the shape of the result card while the first answer loads.
function LoadingCard({ ticker }) {
  return (
    <Card aria-busy="true">
      <p className="sr-only">Loading {ticker}…</p>
      <div className="skeleton h-6 w-48" />
      <div className="mt-6 grid gap-6 sm:grid-cols-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="space-y-2">
            <div className="skeleton h-4 w-28" />
            <div className="skeleton h-10 w-36" />
          </div>
        ))}
      </div>
      <div className="skeleton mt-6 h-3 w-2/3" />
      <p className="mt-4 text-sm text-muted">Pulling {ticker}'s filings from SEC EDGAR…</p>
    </Card>
  )
}
