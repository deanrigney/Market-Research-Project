import { motion, useReducedMotion } from 'motion/react'

// The panel every section sits in: slightly lighter than the page, faint border, big rounded corners.
export function Card({ children, className = '', ...rest }) {
  return (
    <section {...rest} className={`rounded-2xl border border-line bg-surface/80 p-5 backdrop-blur-sm sm:p-6 ${className}`}>
      {children}
    </section>
  )
}

// Fades and un-blurs its content in (and back out when it leaves).
// With "reduce motion" turned on, it's a plain quick fade.
export function Reveal({ children, delay = 0, className = '' }) {
  const reduce = useReducedMotion()
  const hidden = reduce ? { opacity: 0 } : { opacity: 0, filter: 'blur(8px)', y: 6 }
  const shown = reduce ? { opacity: 1 } : { opacity: 1, filter: 'blur(0px)', y: 0 }
  return (
    <motion.div
      initial={hidden}
      animate={shown}
      exit={hidden}
      transition={{ duration: reduce ? 0.15 : 0.45, delay, ease: 'easeOut' }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

// On phones, wide tables scroll sideways; this says so.
export function SwipeHint() {
  return <p className="mt-1 text-xs text-muted sm:hidden">Swipe sideways to see every column.</p>
}

// A number that fades over to its new value instead of jumping.
export function FadeNumber({ children, className = '' }) {
  return (
    <motion.span
      key={String(children)}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.25 }}
      className={className}
    >
      {children}
    </motion.span>
  )
}
