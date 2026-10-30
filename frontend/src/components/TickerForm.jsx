import { useEffect, useId, useState } from 'react'

const SEARCH_DELAY_MS = 150 // wait this long after a keystroke before searching

// The search box: type a ticker or company name, pick a suggestion (or press Enter on what you typed).
// Calls onSubmit("AAPL"), then clears itself for the next search.
//
// Keyboard: ↑/↓ move through suggestions, Enter picks, Escape closes the list.
// It follows the ARIA "combobox" pattern, so screen readers announce the suggestions.
export default function TickerForm({
  onSubmit,
  placeholder = 'Search a ticker or company, e.g. AAPL or Coca-Cola',
  className = 'w-full max-w-md',
}) {
  const [text, setText] = useState('')
  const [results, setResults] = useState([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1) // which suggestion is highlighted (-1 = none)
  const listId = useId()

  // Fetch suggestions as you type. Same pattern as the model: wait a moment, and cancel the
  // previous request so a slow, older answer can't replace a newer one.
  useEffect(() => {
    const query = text.trim()
    if (!query) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal })
        .then((response) => (response.ok ? response.json() : { results: [] }))
        .then((body) => {
          setResults(body.results)
          setActive(-1)
        })
        .catch(() => {}) // cancelled, or search unavailable: just show no suggestions
    }, SEARCH_DELAY_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [text])

  const showList = open && text.trim() !== '' && results.length > 0

  function choose(ticker) {
    setText('')
    setResults([])
    setOpen(false)
    onSubmit(ticker)
  }

  function handleSubmit(event) {
    event.preventDefault() // stop the browser reloading the page
    // Enter opens the highlighted suggestion, or the top one ("coca" -> KO). An exact ticker is always on top.
    if (showList) return choose(results[Math.max(active, 0)].ticker)
    const ticker = text.trim().toUpperCase()
    if (ticker) choose(ticker)
  }

  function handleKeyDown(event) {
    if (event.key === 'ArrowDown' && results.length) {
      event.preventDefault()
      setOpen(true)
      setActive((i) => (i + 1) % results.length)
    } else if (event.key === 'ArrowUp' && results.length) {
      event.preventDefault()
      setActive((i) => (i <= 0 ? results.length - 1 : i - 1))
    } else if (event.key === 'Escape') {
      setOpen(false)
      setActive(-1)
    }
  }

  return (
    <form onSubmit={handleSubmit} className={`relative ${className}`}>
      <div className="flex items-center rounded-full border border-line bg-surface-2/80 py-1.5 pr-1.5 pl-5 shadow-lg shadow-black/30 focus-within:border-blue-light/50">
        <label htmlFor="ticker" className="sr-only">Search by ticker or company name</label>
        <input
          id="ticker"
          role="combobox"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && active >= 0 ? `${listId}-${active}` : undefined}
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            setOpen(true)
            if (!event.target.value.trim()) setResults([])
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          spellCheck="false"
          className="min-w-0 flex-1 bg-transparent py-1.5 outline-none placeholder:text-muted"
        />
        <button
          type="submit"
          disabled={!text.trim()}
          aria-label="Open stock page"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-blue text-white transition hover:brightness-110 disabled:opacity-40"
        >
          <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4" aria-hidden="true">
            <path d="M4 10h12M11 5l5 5-5 5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      {showList && (
        <ul
          id={listId}
          role="listbox"
          // solid, not glass: a menu must not let the page behind it show through its text
          className="absolute inset-x-0 top-full z-20 mt-2 overflow-hidden rounded-2xl border border-line bg-surface p-1 text-left shadow-2xl shadow-black/60"
        >
          {results.map((result, index) => (
            <li
              key={result.ticker}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              // mousedown (not click) so the box doesn't lose focus and close the list first
              onMouseDown={(event) => {
                event.preventDefault()
                choose(result.ticker)
              }}
              onMouseEnter={() => setActive(index)}
              className={`flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2 ${
                index === active ? 'bg-surface-2' : ''
              }`}
            >
              <span className="w-16 shrink-0 font-medium tabular-nums">{result.ticker}</span>
              <span className="truncate text-sm text-muted">{result.name}</span>
            </li>
          ))}
        </ul>
      )}
    </form>
  )
}
