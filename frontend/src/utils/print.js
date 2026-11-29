// Silent printing for receipts and kitchen tickets, plus a per-browser log of
// what was already printed so a page reload never reprints old orders.

const KEY = 'r3d.printed'

function readPrinted() {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]')
    return new Set(Array.isArray(raw) ? raw : [])
  } catch {
    return new Set()
  }
}

export function printBlob(blob) {
  const url = URL.createObjectURL(blob)
  const frame = document.createElement('iframe')
  frame.setAttribute('aria-hidden', 'true')
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden'
  frame.onload = () => {
    try {
      frame.contentWindow.focus()
      frame.contentWindow.print()
    } catch {
      /* the browser blocked printing; the operator can print manually */
    }
    setTimeout(() => {
      frame.remove()
      URL.revokeObjectURL(url)
    }, 60000)
  }
  frame.src = url
  document.body.appendChild(frame)
}

export function wasPrinted(kind, id) {
  return readPrinted().has(`${kind}:${id}`)
}

export function markPrinted(kind, id) {
  const seen = readPrinted()
  seen.add(`${kind}:${id}`)
  try {
    localStorage.setItem(KEY, JSON.stringify([...seen].slice(-400)))
  } catch {
    /* storage full or disabled: printing still works, just without dedupe */
  }
}

export async function autoPrint(kind, id, fetchBlob) {
  if (wasPrinted(kind, id)) return
  markPrinted(kind, id)
  try {
    const { data } = await fetchBlob()
    printBlob(data)
  } catch {
    /* request failed: skip silently, the order stays visible on screen */
  }
}
