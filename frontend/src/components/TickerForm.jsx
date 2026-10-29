import { useState } from 'react'

// The ticker box. Calls onSubmit("AAPL") when you press Enter or click the button.
export default function TickerForm({ onSubmit, busy }) {
  const [text, setText] = useState('')

  function handleSubmit(event) {
    event.preventDefault() // stop the browser reloading the page
    const ticker = text.trim().toUpperCase()
    if (ticker) onSubmit(ticker)
  }

  return (
    <form onSubmit={handleSubmit} className="flex gap-2">
      <label htmlFor="ticker" className="sr-only">Ticker</label>
      <input
        id="ticker"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder="Ticker, e.g. AAPL"
        autoComplete="off"
        className="w-full max-w-xs rounded border border-neutral-700 bg-neutral-900 px-3 py-2 uppercase placeholder:normal-case"
      />
      <button
        type="submit"
        disabled={busy || !text.trim()}
        className="rounded bg-neutral-100 px-4 py-2 font-medium text-neutral-950 disabled:opacity-50"
      >
        Run model
      </button>
    </form>
  )
}
