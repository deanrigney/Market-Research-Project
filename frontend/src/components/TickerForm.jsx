import { useState } from 'react'

// The ticker box: a pill with the run button inside it.
// Calls onSubmit("AAPL") when you press Enter or click the arrow.
export default function TickerForm({ onSubmit, busy }) {
  const [text, setText] = useState('')

  function handleSubmit(event) {
    event.preventDefault() // stop the browser reloading the page
    const ticker = text.trim().toUpperCase()
    if (ticker) onSubmit(ticker)
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex w-full max-w-md items-center rounded-full border border-line bg-surface-2/80 py-1.5 pr-1.5 pl-5 shadow-lg shadow-black/30 focus-within:border-blue-light/50"
    >
      <label htmlFor="ticker" className="sr-only">Ticker</label>
      <input
        id="ticker"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Enter a ticker, e.g. AAPL"
        autoComplete="off"
        spellCheck="false"
        className="min-w-0 flex-1 bg-transparent py-1.5 uppercase outline-none placeholder:text-muted placeholder:normal-case"
      />
      <button
        type="submit"
        disabled={busy || !text.trim()}
        aria-label="Run model"
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue text-white transition hover:brightness-110 disabled:opacity-40"
      >
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4" aria-hidden="true">
          <path d="M4 10h12M11 5l5 5-5 5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </form>
  )
}
