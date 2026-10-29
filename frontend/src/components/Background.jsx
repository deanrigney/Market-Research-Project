import { AnimatePresence, motion } from 'motion/react'
import { BACKGROUNDS } from '../backgrounds'

// The photo behind the whole page, fixed in place while you scroll, with a dark navy overlay so
// text stays readable: lighter at the top (the photo shows through), darker further down.
export function Background({ id }) {
  const background = BACKGROUNDS.find((b) => b.id === id)

  return (
    <div aria-hidden="true" className="fixed inset-0 -z-10 bg-ink">
      <AnimatePresence>
        {background?.src && (
          <motion.div
            key={background.id}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.6 }}
            className="absolute inset-0 bg-cover"
            style={{ backgroundImage: `url(${background.src})`, backgroundPosition: background.position }}
          />
        )}
      </AnimatePresence>
      <div className="absolute inset-0 bg-gradient-to-b from-ink/65 via-ink/80 to-ink/95" />
    </div>
  )
}

// The small button in the top bar that cycles through the backgrounds.
export function BackgroundButton({ id, onClick }) {
  const current = BACKGROUNDS.find((b) => b.id === id)
  return (
    <button
      onClick={onClick}
      title="Change the background"
      className="flex items-center gap-1.5 rounded-full px-3 py-1 text-muted transition hover:bg-surface-2 hover:text-neutral-200"
    >
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" className="h-3.5 w-3.5" aria-hidden="true">
        <rect x="2.5" y="4" width="15" height="12" rx="2" />
        <path d="M2.5 13l4-4 3.5 3.5 2.5-2.5 5 4.5" strokeLinejoin="round" />
      </svg>
      <span>Background: {current?.label}</span>
    </button>
  )
}
