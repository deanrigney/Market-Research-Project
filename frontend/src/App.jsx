import { useEffect, useState } from 'react'
import { motion, MotionConfig } from 'motion/react'

function App() {
  // status is "loading" at first, then "ok" or "error"
  const [status, setStatus] = useState('loading')
  const [errorMessage, setErrorMessage] = useState('')

  // Runs once when the page loads: ask the backend if it's alive.
  useEffect(() => {
    fetch('/api/health')
      .then((response) => {
        if (!response.ok) throw new Error(`Backend replied with HTTP ${response.status}`)
        return response.json()
      })
      .then((data) => setStatus(data.status))
      .catch((error) => {
        setStatus('error')
        setErrorMessage(error.message)
      })
  }, [])

  return (
    // reducedMotion="user" turns animations off for people who ask their OS for less motion
    <MotionConfig reducedMotion="user">
      <main className="min-h-screen bg-neutral-950 text-neutral-100 flex flex-col items-center justify-center gap-4 p-6">
        <h1 className="text-3xl font-semibold">Market Research</h1>

        {status === 'loading' && <p className="text-neutral-400">Checking backend…</p>}

        {status !== 'loading' && (
          <motion.p
            initial={{ opacity: 0, filter: 'blur(6px)' }}
            animate={{ opacity: 1, filter: 'blur(0px)' }}
            transition={{ duration: 0.5 }}
            className={status === 'ok' ? 'text-green-400' : 'text-red-400'}
          >
            {status === 'ok'
              ? 'Backend: ok'
              : `Backend not reachable. Is it running on port 8000? (${errorMessage})`}
          </motion.p>
        )}
      </main>
    </MotionConfig>
  )
}

export default App
