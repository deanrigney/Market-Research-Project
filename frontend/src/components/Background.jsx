import { AnimatePresence, motion } from 'motion/react'
import { BACKGROUNDS, OVERLAY_OPACITY } from '../backgrounds'

// Everything behind the page, fixed in place while you scroll. Nothing else on the page needs
// to know which background is on: this component handles photos and the plain "glows" look.
export function Background({ id }) {
  const background = BACKGROUNDS.find((b) => b.id === id) ?? BACKGROUNDS[0]
  const { top, middle, bottom } = OVERLAY_OPACITY
  const ink = (alpha) => `rgb(7 13 23 / ${alpha})` // --color-ink at this opacity

  return (
    <div aria-hidden="true" className="fixed inset-0 -z-10 overflow-hidden bg-ink">
      <AnimatePresence>
        <motion.div
          key={background.id}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.6 }}
          className="absolute inset-0"
        >
          {background.type === 'image' ? (
            <>
              <div
                className="absolute inset-0 bg-cover"
                style={{ backgroundImage: `url(${background.src})`, backgroundPosition: background.position }}
              />
              {/* dark overlay so text stays readable: lighter at the top, darker further down */}
              <div
                className="absolute inset-0"
                style={{ background: `linear-gradient(to bottom, ${ink(top)}, ${ink(middle)} 50%, ${ink(bottom)})` }}
              />
            </>
          ) : (
            // "glows": a soft royal-blue spotlight behind the heading
            <div className="glow top-[-120px] left-1/2 h-[380px] w-[720px] max-w-[90vw] -translate-x-1/2 bg-gradient-to-r from-blue/25 to-blue/10" />
          )}
        </motion.div>
      </AnimatePresence>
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
