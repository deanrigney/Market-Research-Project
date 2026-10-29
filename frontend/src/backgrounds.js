// The background photos you can switch between. The files live in frontend/public/backgrounds/
// (web-sized copies of the originals in reference/design/) and are kept out of git, because the
// photos aren't ours to publish. If a file is missing, the page just shows the plain navy background.

export const BACKGROUNDS = [
  { id: 'flagg', label: 'Flagg', src: '/backgrounds/flagg.jpg', position: '60% 25%' },
  { id: 'kyrie', label: 'Kyrie', src: '/backgrounds/kyrie.webp', position: '50% 30%' },
  { id: 'plain', label: 'Plain', src: null },
]

const STORAGE_KEY = 'background'

// The browser remembers your choice in localStorage (a small per-site storage box).
// It can be unavailable (e.g. private browsing), so failures just fall back to the first photo.
export function loadBackground() {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY)
    if (BACKGROUNDS.some((b) => b.id === saved)) return saved
  } catch {
    // storage blocked: use the default
  }
  return BACKGROUNDS[0].id
}

export function saveBackground(id) {
  try {
    window.localStorage.setItem(STORAGE_KEY, id)
  } catch {
    // storage blocked: the choice just won't be remembered
  }
}

export function nextBackground(id) {
  const index = BACKGROUNDS.findIndex((b) => b.id === id)
  return BACKGROUNDS[(index + 1) % BACKGROUNDS.length].id
}
