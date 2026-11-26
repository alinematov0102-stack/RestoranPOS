const LOCALES = { uz: 'uz-UZ', ru: 'ru-RU', en: 'en-US' }

export function money(value, currency = 'UZS', lang = 'uz') {
  const amount = Number(value || 0)
  const formatted = new Intl.NumberFormat(LOCALES[lang] || 'uz-UZ', {
    maximumFractionDigits: 0,
  }).format(amount)
  return `${formatted} ${currency}`
}

export function number(value, lang = 'uz') {
  return new Intl.NumberFormat(LOCALES[lang] || 'uz-UZ').format(Number(value || 0))
}

export function dateTime(value, lang = 'uz') {
  if (!value) return '—'
  return new Intl.DateTimeFormat(LOCALES[lang] || 'uz-UZ', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(value))
}

export function dateOnly(value, lang = 'uz') {
  if (!value) return '—'
  return new Intl.DateTimeFormat(LOCALES[lang] || 'uz-UZ', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  }).format(new Date(value))
}

export function timeOnly(value, lang = 'uz') {
  if (!value) return '—'
  return new Intl.DateTimeFormat(LOCALES[lang] || 'uz-UZ', {
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(value))
}

export function todayISO() {
  const now = new Date()
  const offset = now.getTimezoneOffset()
  return new Date(now.getTime() - offset * 60000).toISOString().slice(0, 10)
}

export function monthStartISO() {
  const now = new Date()
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10)
}

export function uuid() {
  if (crypto?.randomUUID) return crypto.randomUUID()
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const random = (Math.random() * 16) | 0
    const value = char === 'x' ? random : (random & 0x3) | 0x8
    return value.toString(16)
  })
}

export function debounce(fn, delay = 350) {
  let timer = null
  return (...args) => {
    clearTimeout(timer)
    timer = setTimeout(() => fn(...args), delay)
  }
}

/** Convert an uploaded image to WebP before upload to cut payload size. */
export function toWebp(file, maxWidth = 1000, quality = 0.82) {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith('image/')) return reject(new Error('not an image'))
    const image = new Image()
    const url = URL.createObjectURL(file)
    image.onload = () => {
      const scale = Math.min(1, maxWidth / image.width)
      const canvas = document.createElement('canvas')
      canvas.width = Math.round(image.width * scale)
      canvas.height = Math.round(image.height * scale)
      canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height)
      canvas.toBlob(
        (blob) => {
          URL.revokeObjectURL(url)
          if (!blob) return resolve(file)
          resolve(new File([blob], `${file.name.replace(/\.[^.]+$/, '')}.webp`, { type: 'image/webp' }))
        },
        'image/webp',
        quality,
      )
    }
    image.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('image load failed'))
    }
    image.src = url
  })
}
