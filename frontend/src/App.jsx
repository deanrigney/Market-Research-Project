import { useEffect, useState } from 'react'
import { AnimatePresence, MotionConfig } from 'motion/react'
import { loadBackground, nextBackground, saveBackground } from './backgrounds'
import { Background, BackgroundButton } from './components/Background'
import { Reveal } from './components/Card'
import Methodology from './components/Methodology'
import StockPage from './components/StockPage'
import TickerForm from './components/TickerForm'

// Which page to show comes from the part of the address after "#":
//   #/                       -> home (search)
//   #/stock/AAPL             -> Apple's page, Overview tab
//   #/stock/AAPL/financials  -> Apple's page, Financials tab
//   #/stock/AAPL/valuation   -> Apple's page, Valuation tab
//   #/methodology            -> Methodology (the older "#methodology" works too)
function readAddress() {
  const [first, ticker, tab] = window.location.hash.replace(/^#\/?/, '').split('/')
  if (first === 'methodology') return { page: 'methodology' }
  if (first === 'stock' && ticker) {
    return {
      page: 'stock',
      ticker: decodeURIComponent(ticker).toUpperCase(),
      tab: ['financials', 'valuation'].includes(tab) ? tab : 'overview',
    }
  }
  return { page: 'home' }
}

// Picking a company in the search box just changes the address; the hashchange listener does the rest.
function openStock(ticker) {
  window.location.hash = `#/stock/${ticker}`
}

const DISCLAIMER =
  'This is a learning and research tool, not investment advice. ' +
  'Numbers come from public filings and simple assumptions and may be wrong.'

function App() {
  const [address, setAddress] = useState(readAddress)
  const [background, setBackground] = useState(loadBackground)
  const [lastResult, setLastResult] = useState(null) // the last model run, for the Methodology page

  // Follow the address bar, so links, bookmarks and the browser's back button all work.
  useEffect(() => {
    const onHashChange = () => {
      setAddress(readAddress())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  function switchBackground() {
    const next = nextBackground(background)
    setBackground(next)
    saveBackground(next)
  }

  const { page } = address
  // A new key makes the page fade out and the next one fade in (a new company counts as a new page).
  const pageKey = page === 'stock' ? `stock-${address.ticker}` : page

  return (
    <MotionConfig reducedMotion="user">
      <Background id={background} />
      <div className="relative min-h-screen overflow-x-hidden">
        <main className="relative mx-auto max-w-5xl space-y-6 px-4 py-6 sm:py-8">
          {/* Top bar. z-30 keeps the search suggestions above the cards below. */}
          <nav className="relative z-30 flex flex-wrap items-center justify-between gap-2 text-sm">
            <a href="#/" className="glass-card rounded-full px-4 py-1.5 font-medium text-neutral-200 hover:text-white">
              Market Research
            </a>
            {page !== 'home' && (
              // On a phone the search drops to its own full-width row; on a laptop it sits in the middle.
              <TickerForm
                onSubmit={openStock}
                placeholder="Search a ticker or company"
                className="order-last w-full sm:order-none sm:w-auto sm:max-w-sm sm:flex-1"
              />
            )}
            <div className="glass-card flex flex-wrap items-center gap-1 rounded-full p-1">
              <a
                href="#/methodology"
                aria-current={page === 'methodology' ? 'page' : undefined}
                className={`rounded-full px-3 py-1 transition ${
                  page === 'methodology' ? 'bg-surface-2 text-neutral-100' : 'text-muted hover:text-neutral-200'
                }`}
              >
                Methodology
              </a>
              <BackgroundButton id={background} onClick={switchBackground} />
            </div>
          </nav>

          <AnimatePresence mode="wait">
            <Reveal key={pageKey}>
              {page === 'methodology' ? (
                <Methodology lastResult={lastResult} />
              ) : page === 'stock' ? (
                <StockPage ticker={address.ticker} tab={address.tab} onModelResult={setLastResult} />
              ) : (
                <Home />
              )}
            </Reveal>
          </AnimatePresence>

          <footer className="border-t border-line pt-5 pb-4 text-center text-xs text-muted">{DISCLAIMER}</footer>
        </main>
      </div>
    </MotionConfig>
  )
}

// The landing page: one big heading and the search box.
function Home() {
  return (
    <header className="relative z-20 flex flex-col items-center gap-4 pt-16 pb-24 text-center sm:pt-24">
      <h1 className="text-gradient text-4xl font-bold tracking-tight sm:text-5xl">Market Research</h1>
      <p className="max-w-xl text-muted">
        Search any US-listed company to see its key stats and a DCF valuation built from its SEC filings, with every
        number traced to its source.{' '}
        <a href="#/methodology" className="text-neutral-200 underline-offset-2 hover:underline">How the valuation works</a>
      </p>
      <TickerForm onSubmit={openStock} />
      <p className="text-sm text-muted">
        Try{' '}
        {['AAPL', 'KO', 'NKE'].map((ticker, index) => (
          <span key={ticker}>
            {index > 0 && ', '}
            <a href={`#/stock/${ticker}`} className="text-blue-light underline-offset-2 hover:underline">{ticker}</a>
          </span>
        ))}
        .
      </p>
    </header>
  )
}

export default App
