const KEY = 'r3d.public.orders'

function readList() {
  try {
    const value = JSON.parse(localStorage.getItem(KEY) || '[]')
    return Array.isArray(value) ? value.filter((item) => typeof item === 'string') : []
  } catch (err) {
    return []
  }
}

export function rememberOrder(uuid) {
  if (!uuid) return
  const ids = readList().filter((item) => item !== uuid)
  ids.unshift(uuid)
  try {
    localStorage.setItem(KEY, JSON.stringify(ids.slice(0, 50)))
  } catch (err) {
    /* storage may be blocked in private mode */
  }
}

export function readOrderIds() {
  const ids = [...readList()]
  try {
    for (let index = 0; index < localStorage.length; index += 1) {
      const key = localStorage.key(index) || ''
      if (!key.startsWith('r3d.public.last.')) continue
      const value = localStorage.getItem(key)
      if (value && !ids.includes(value)) ids.push(value)
    }
  } catch (err) {
    /* ignore */
  }
  return ids
}
