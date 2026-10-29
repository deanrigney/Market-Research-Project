import { useEffect, useMemo, useState } from 'react'
import { motion, MotionConfig } from 'motion/react'
import { fetchModel } from './api'
import Assumptions from './components/Assumptions'
import HistoryTable from './components/HistoryTable'
import Methodology from './components/Methodology'
import ResultCard from './components/ResultCard'
import TickerForm from './components/TickerForm'
import Walkthrough from './components/Walkthrough'
import Warnings from './components/Warnings'

// Which page to show comes from the end of the address: localhost:5173/#methodology
function pageFromAddress() {
  return window.location.hash === '#methodology' ? 'methodology' : 'model'
}

const DISCLAIMER =
  'This is a learning and research tool, not investment advice. ' +
  'Numbers come from public filings and simple assumptions and may be wrong.'

const EDIT_DELAY_MS = 500 // wait this long after you stop typing before recalculating

function App() {
  const [page, setPage] = useState(pageFromAddress)
  const [ticker, setTicker] = useState(null)
  const [runId, setRunId] = useState(0) // bumps on every "Run model", even for the same ticker
  const [drafts, setDrafts] = useState({}) // what you've typed in the assumption boxes, in %
  const [manualPrice, setManualPrice] = useState(null)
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
  const requestKey = `${ticker}|${runId}|${overridesKey}|${manualPrice}`
  const loading = ticker !== null && answeredKey !== requestKey

  // Run the model whenever the ticker, your edits or the typed price change.
  useEffect(() => {
    if (!ticker) return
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
        })
        .catch((err) => {
          if (err.name === 'AbortError') return // cancelled on purpose
          setError(err)
          setAnsweredKey(requestKey)
        })
    }, isEdit ? EDIT_DELAY_MS : 0)

    // Cleanup runs before the next run (or when the page closes): cancel the old timer and request,
    // so an older, slower answer can never overwrite a newer one.
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [ticker, overridesKey, manualPrice, requestKey])

  // Follow the address bar, so links and the browser's back button switch pages.
  useEffect(() => {
    const onHashChange = () => {
      setPage(pageFromAddress())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  function runTicker(newTicker) {
    setTicker(newTicker)
    setRunId((id) => id + 1)
    setDrafts({})
    setManualPrice(null)
    setPriceText('')
    setResult(null)
    setError(null)
  }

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
    <MotionConfig reducedMotion="user">
      <main className="mx-auto min-h-screen max-w-5xl space-y-5 px-4 py-8">
        <nav className="flex gap-4 text-sm">
          <a href="#" className={page === 'model' ? 'text-neutral-100' : 'text-neutral-400 hover:text-neutral-200'}>Model</a>
          <a href="#methodology" className={page === 'methodology' ? 'text-neutral-100' : 'text-neutral-400 hover:text-neutral-200'}>Methodology</a>
        </nav>

        {page === 'methodology' ? (
          <Methodology lastResult={result} />
        ) : (
        <>
        <header className="space-y-1">
          <h1 className="text-3xl font-semibold">Model Builder</h1>
          <p className="text-neutral-400">
            A simple 5-year DCF built from SEC filings. <a href="#methodology" className="text-sky-400 underline">How it works</a>
          </p>
        </header>

        <TickerForm onSubmit={runTicker} busy={loading && !result} />

        {loading && !result && <p className="text-neutral-400">Loading {ticker}…</p>}

        {error && (
          <section className="rounded border border-red-800 bg-red-950/40 p-4 text-red-200">
            <p>{error.message}</p>
            {error.code === 'price_unavailable' && (
              <form onSubmit={submitPrice} className="mt-3 flex items-center gap-2">
                <label htmlFor="price">Share price ($)</label>
                <input
                  id="price"
                  type="number"
                  step="0.01"
                  min="0"
                  inputMode="decimal"
                  value={priceText}
                  onChange={(event) => setPriceText(event.target.value)}
                  className="w-28 rounded border border-neutral-700 bg-neutral-900 px-2 py-1 text-right text-neutral-100"
                />
                <button type="submit" className="rounded bg-neutral-100 px-3 py-1 text-neutral-950">Use price</button>
              </form>
            )}
          </section>
        )}

        {result && (
          <motion.div
            key={result.company.ticker}
            initial={{ opacity: 0 }}
            animate={{ opacity: loading ? 0.6 : 1 }}
            transition={{ duration: 0.3 }}
            className="space-y-5"
          >
            {loading && <p className="text-sm text-neutral-400">Updating…</p>}
            <ResultCard company={result.company} price={result.price} valuation={result.valuation} />
            <Warnings industryWarning={result.industry_warning} warnings={result.warnings} />
            <Assumptions assumptions={result.assumptions} drafts={drafts} onDraftChange={changeDraft} />
            <Walkthrough result={result} />
            <HistoryTable history={result.history} cik={result.company.cik} fcfNote={result.history_fcf_note} />
            <section className="text-sm text-neutral-400">
              <h2 className="font-medium text-neutral-300">Limitations</h2>
              <ul className="list-disc pl-5">
                {result.notes.map((note) => <li key={note}>{note}</li>)}
              </ul>
            </section>
          </motion.div>
        )}
        </>
        )}

        <footer className="border-t border-neutral-800 pt-4 text-sm text-neutral-400">{DISCLAIMER}</footer>
      </main>
    </MotionConfig>
  )
}

export default App
