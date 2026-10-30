import { useEffect, useState } from 'react'
import { AnimatePresence } from 'motion/react'
import { fetchStock } from '../api'
import { percent, perShare } from '../format'
import { Card, Reveal } from './Card'
import FinancialsTab from './FinancialsTab'
import NewsCard from './NewsCard'
import PriceChart from './PriceChart'
import StatsGrid from './StatsGrid'
import ValuationTab from './ValuationTab'

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'financials', label: 'Financials' },
  { id: 'valuation', label: 'Valuation' },
]

// One company's page: header, then Overview | Financials | Valuation tabs.
// The ticker and tab come from the address (#/stock/AAPL, #/stock/AAPL/financials or
// #/stock/AAPL/valuation), so App passes them in.
export default function StockPage({ ticker, tab, onModelResult }) {
  // The latest answer, labeled with the ticker it's for: {ticker, stock} or {ticker, error}.
  const [answer, setAnswer] = useState(null)
  // Your Valuation edits live here, not in the tab, so they're still there when you come back.
  const [drafts, setDrafts] = useState({}) // what you've typed in the assumption boxes, in %
  const [manualPrice, setManualPrice] = useState(null)

  // Load the name, price and stats once per ticker. Same cancel pattern as the model:
  // if you switch companies quickly, the older request is cancelled.
  useEffect(() => {
    const controller = new AbortController()
    fetchStock(ticker, controller.signal)
      .then((body) => setAnswer({ ticker, stock: body }))
      .catch((err) => {
        if (err.name !== 'AbortError') setAnswer({ ticker, error: err })
      })
    return () => controller.abort()
  }, [ticker])

  // Only use an answer for this ticker; one for the previous company means we're still loading.
  const current = answer?.ticker === ticker ? answer : null
  const stock = current?.stock ?? null
  const error = current?.error ?? null
  const loading = current === null
  const unknown = error?.code === 'unknown_ticker'

  return (
    <div className="space-y-6">
      <StockHeader ticker={ticker} stock={stock} loading={loading} />

      {!unknown && (
        <nav aria-label="Stock page sections" className="glass-card inline-flex rounded-full p-1 text-sm">
          {TABS.map(({ id, label }) => (
            <a
              key={id}
              href={id === 'overview' ? `#/stock/${ticker}` : `#/stock/${ticker}/${id}`}
              aria-current={tab === id ? 'page' : undefined}
              className={`rounded-full px-4 py-1.5 transition ${
                tab === id ? 'bg-surface-2 text-neutral-100' : 'text-muted hover:text-neutral-200'
              }`}
            >
              {label}
            </a>
          ))}
        </nav>
      )}

      <AnimatePresence mode="wait">
        {tab === 'financials' && !unknown ? (
          <Reveal key={`financials-${ticker}`}>
            <FinancialsTab ticker={ticker} />
          </Reveal>
        ) : tab === 'valuation' && !unknown ? (
          <Reveal key={`valuation-${ticker}`}>
            <ValuationTab
              ticker={ticker}
              drafts={drafts}
              setDrafts={setDrafts}
              manualPrice={manualPrice}
              setManualPrice={setManualPrice}
              onResult={onModelResult}
            />
          </Reveal>
        ) : (
          <Reveal key={`overview-${ticker}`}>
            <Overview stock={stock} error={error} />
          </Reveal>
        )}
      </AnimatePresence>
    </div>
  )
}

// Name, ticker, exchange and sector on the left; price and today's change on the right.
function StockHeader({ ticker, stock, loading }) {
  const price = stock?.price
  const up = price?.change >= 0
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3 pt-4">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-gradient text-3xl font-bold tracking-tight sm:text-4xl">{stock?.name ?? ticker}</h1>
          <span className="rounded-full border border-line bg-surface-2 px-2.5 py-0.5 text-xs font-medium text-neutral-300">
            {ticker}
          </span>
          {stock?.is_etf && (
            <span className="rounded-full border border-line px-2.5 py-0.5 text-xs text-muted">Fund (ETF)</span>
          )}
        </div>
        {stock ? (
          <p className="mt-1 text-sm text-muted">
            {[stock.exchange, stock.sector, stock.industry].filter(Boolean).join(' · ')}
          </p>
        ) : loading ? (
          <div className="skeleton mt-2 h-4 w-56" />
        ) : null}
      </div>

      {price ? (
        <div className="sm:text-right">
          <div className="text-3xl font-semibold tracking-tight tabular-nums sm:text-4xl">{perShare(price.price)}</div>
          {price.change !== null && (
            <span
              className={`mt-1 inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-sm font-medium tabular-nums ${
                up ? 'bg-up/10 text-up' : 'bg-down/10 text-down'
              }`}
            >
              <svg viewBox="0 0 20 20" fill="currentColor" className={`h-3.5 w-3.5 ${up ? '' : 'rotate-180'}`} aria-hidden="true">
                <path d="M10 4l6 8H4z" />
              </svg>
              {up ? '+' : '−'}{perShare(Math.abs(price.change))} ({up ? '+' : '−'}{percent(Math.abs(price.change_pct), 2)})
              <span className="sr-only">today</span>
            </span>
          )}
        </div>
      ) : null}
    </header>
  )
}

// The Overview tab: price chart, key stats, then the latest news.
function Overview({ stock, error }) {
  if (error) {
    return (
      <section className="rounded-2xl border border-down/20 bg-down/[0.05] p-5 sm:p-6">
        <p className="text-red-200">{error.message}</p>
        {error.code !== 'unknown_ticker' && (
          <p className="mt-2 text-sm text-neutral-300">
            You can still open the <span className="text-neutral-100">Valuation</span> tab and type a share price by hand.
          </p>
        )}
      </section>
    )
  }
  if (!stock) return <OverviewLoading />

  return (
    <div className="space-y-6">
      <Card>
        {stock.has_history ? (
          <PriceChart ticker={stock.ticker} />
        ) : (
          <p className="text-sm text-neutral-300">No price chart: {stock.history_note}</p>
        )}
      </Card>
      <StatsGrid stats={stock.stats} cik={stock.cik} />
      <p className="px-1 text-xs text-muted">
        Price: {stock.price.source}
        {stock.price.fetched_at && `, fetched ${new Date(stock.price.fetched_at).toLocaleString()}`}.
      </p>
      <NewsCard ticker={stock.ticker} companyName={stock.name} />
    </div>
  )
}

// Shimmering placeholders in the shape of the stats while they load.
function OverviewLoading() {
  return (
    <div aria-busy="true" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <p className="sr-only">Loading key stats…</p>
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="glass-card space-y-2 rounded-2xl p-4">
          <div className="skeleton h-4 w-24" />
          <div className="skeleton h-8 w-36" />
          <div className="skeleton h-3 w-44" />
        </div>
      ))}
    </div>
  )
}
