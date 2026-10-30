import { useEffect, useState } from 'react'
import { fetchNews } from '../api'
import { Card } from './Card'

const PAGE_SIZE = 10

// When an article came out, short: "3h ago" today, otherwise "Oct 27".
function when(publishedAt) {
  const published = new Date(publishedAt)
  const hours = (Date.now() - published) / 36e5
  if (hours < 1) return 'just now'
  if (hours < 24) return `${Math.floor(hours)}h ago`
  return published.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
}

// "Latest news": headlines from the last 30 days, linking out to the publisher.
// We only show headline, source and date; the article itself stays on the publisher's site.
export default function NewsCard({ ticker, companyName }) {
  const [answer, setAnswer] = useState(null) // {ticker, data} or {ticker, error}
  const [onlyAbout, setOnlyAbout] = useState(true) // true: only headlines that name the company
  const [shown, setShown] = useState(PAGE_SIZE)

  useEffect(() => {
    const controller = new AbortController()
    fetchNews(ticker, controller.signal)
      .then((data) => setAnswer({ ticker, data }))
      .catch((err) => {
        if (err.name !== 'AbortError') setAnswer({ ticker, error: err })
      })
    return () => controller.abort()
  }, [ticker])

  const current = answer?.ticker === ticker ? answer : null

  function choose(about) {
    setOnlyAbout(about)
    setShown(PAGE_SIZE) // start again from the top
  }

  let body
  if (!current) {
    body = (
      <div aria-busy="true" className="mt-4 space-y-3">
        <p className="sr-only">Loading news…</p>
        {[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-10 w-full" />)}
      </div>
    )
  } else if (current.error) {
    body = <p className="mt-3 text-sm text-neutral-300">News isn't available right now. {current.error.message}</p>
  } else {
    const all = current.data.articles
    const articles = onlyAbout ? all.filter((a) => a.about_company) : all
    body = (
      <>
        {articles.length === 0 ? (
          <p className="mt-4 text-sm text-neutral-300">
            {onlyAbout
              ? `No headlines named ${companyName} in the last ${current.data.days} days.`
              : `No news in the last ${current.data.days} days.`}
          </p>
        ) : (
          <ul className="mt-2 divide-y divide-line">
            {articles.slice(0, shown).map((article) => (
              <li key={article.id}>
                <a
                  href={article.url}
                  target="_blank"
                  rel="noreferrer"
                  className="group -mx-2 block rounded-lg px-2 py-3 transition hover:bg-white/[0.03]"
                >
                  <p className="text-sm text-neutral-100 group-hover:text-blue-light">{article.headline}</p>
                  <p className="mt-0.5 text-xs text-muted">
                    {article.source} · <time dateTime={article.published_at}>{when(article.published_at)}</time>
                  </p>
                </a>
              </li>
            ))}
          </ul>
        )}
        {articles.length > shown && (
          <button
            type="button"
            onClick={() => setShown(shown + PAGE_SIZE)}
            className="mt-3 rounded-full border border-line px-3 py-1 text-sm text-neutral-300 transition hover:bg-surface-2"
          >
            Show more ({articles.length - shown} left)
          </button>
        )}
        <p className="mt-4 text-xs text-muted">
          {all.length} headlines in the last {current.data.days} days, {all.filter((a) => a.about_company).length} naming{' '}
          {companyName} or {ticker} in the headline. Links open the publisher's site. Source: {current.data.source}.
        </p>
      </>
    )
  }

  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">Latest news</h2>
        <div role="group" aria-label="Which headlines" className="flex rounded-full border border-line bg-surface-2/40 p-0.5 text-sm">
          {[
            { about: true, label: `About ${ticker}` },
            { about: false, label: 'All mentions' },
          ].map(({ about, label }) => (
            <button
              key={label}
              type="button"
              onClick={() => choose(about)}
              aria-pressed={onlyAbout === about}
              className={`rounded-full px-3 py-1 transition ${
                onlyAbout === about ? 'bg-surface-2 text-neutral-100' : 'text-muted hover:text-neutral-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {body}
    </Card>
  )
}
