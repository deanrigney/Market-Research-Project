// Background settings: which backgrounds you can switch between, and how dark the overlay is.
// Photo files live in frontend/public/backgrounds/ (web-sized copies of the originals in
// reference/design/) and are kept out of git, because the photos aren't ours to publish.
// If a photo file is missing, the page just shows the plain navy background.

// type "image" shows a photo; type "glows" is near-black navy with a soft spotlight glow.
// (A "video" type can be added later.)
export const BACKGROUNDS = [
  { id: 'flagg', label: 'Flagg', type: 'image', src: '/backgrounds/flagg.jpg', position: '60% 25%' },
  { id: 'kyrie', label: 'Kyrie', type: 'image', src: '/backgrounds/kyrie.webp', position: '50% 30%' },
  { id: 'plain', label: 'Plain', type: 'glows' },
]

// How dark the overlay between the photo and the content is (0 = invisible, 1 = solid),
// at the top, middle and bottom of the screen. Raise these if text gets hard to read.
export const OVERLAY_OPACITY = { top: 0.65, middle: 0.8, bottom: 0.95 }

const STORAGE_KEY = 'background'

// The browser remembers your choice in localStorage (a small per-site storage box).
// It can be unavailable (e.g. private browsing), so failures just fall back to the first option.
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
