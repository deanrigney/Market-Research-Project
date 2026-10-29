import { useEffect, useMemo, useState } from 'react'
import { AnimatePresence, motion, MotionConfig } from 'motion/react'
import { fetchModel } from './api'
import { loadBackground, nextBackground, saveBackground } from './backgrounds'
import Assumptions from './components/Assumptions'
import { Background, BackgroundButton } from './components/Background'
import { Card, Reveal } from './components/Card'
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
  const [background, setBackground] = useState(loadBackground)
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

  function switchBackground() {
    const next = nextBackground(background)
    setBackground(next)
    saveBackground(next)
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

  const navLink = (target, label) => (
    <a
      href={target === 'model' ? '#' : `#${target}`}
      className={`rounded-full px-3 py-1 transition ${
        page === target ? 'bg-surface-2 text-neutral-100' : 'text-muted hover:text-neutral-200'
      }`}
    >
      {label}
    </a>
  )

  return (
    <MotionConfig reducedMotion="user">
      <Background id={background} />
      <div className="relative min-h-screen overflow-x-hidden">
        {/* soft spotlight glow behind the heading (the photo gives enough color when one is on) */}
        {background === 'plain' && (
          <div aria-hidden="true" className="glow top-[-120px] left-1/2 h-[380px] w-[720px] max-w-[90vw] -translate-x-1/2 bg-gradient-to-r from-blue/25 to-blue/10" />
        )}

        <main className="relative mx-auto max-w-5xl space-y-6 px-4 py-6 sm:py-8">
          <nav className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="glass rounded-full px-4 py-1.5 font-medium text-neutral-200">Market Research</span>
            <div className="glass flex flex-wrap items-center gap-1 rounded-full p-1">
              {navLink('model', 'Model')}
              {navLink('methodology', 'Methodology')}
              <BackgroundButton id={background} onClick={switchBackground} />
            </div>
          </nav>

          <AnimatePresence mode="wait">
            {page === 'methodology' ? (
              <Reveal key="methodology">
                <Methodology lastResult={result} />
              </Reveal>
            ) : (
              <Reveal key="model" className="space-y-6">
                <header className="flex flex-col items-center gap-4 pt-6 pb-2 text-center">
                  <h1 className="text-gradient text-4xl font-bold tracking-tight sm:text-5xl">Model Builder</h1>
                  <p className="max-w-xl text-muted">
                    A simple 5-year DCF built from SEC filings, with every number traced to its source.{' '}
                    <a href="#methodology" className="text-neutral-200 underline-offset-2 hover:underline">How it works</a>
                  </p>
                  <TickerForm onSubmit={runTicker} busy={loading && !result} />
                </header>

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
                    <Reveal key={result.company.ticker}>
                      <motion.div animate={{ opacity: loading ? 0.65 : 1 }} transition={{ duration: 0.2 }} className="space-y-6">
                        <ResultCard company={result.company} price={result.price} valuation={result.valuation} updating={loading} />
                        <Warnings industryWarning={result.industry_warning} warnings={result.warnings} />
                        <Assumptions assumptions={result.assumptions} drafts={drafts} onDraftChange={changeDraft} />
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
                  ) : !error ? (
                    <Reveal key="empty">
                      <Card className="text-center">
                        <p className="text-neutral-200">Type a ticker above to build a DCF from the company's 10-K filings.</p>
                        <p className="mt-1 text-sm text-muted">For example AAPL, MSFT or KO.</p>
                      </Card>
                    </Reveal>
                  ) : null}
                </AnimatePresence>
              </Reveal>
            )}
          </AnimatePresence>

          <footer className="border-t border-line pt-5 pb-4 text-center text-xs text-muted">{DISCLAIMER}</footer>
        </main>
      </div>
    </MotionConfig>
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

export default App
