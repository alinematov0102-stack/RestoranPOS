// Card tilt + scroll reveal, ported from the legacy ff-3d.js (cosmetic only).
const reduce = () => window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches
const finePointer = () => window.matchMedia && matchMedia('(hover: hover) and (pointer: fine)').matches

export const vTilt = {
  mounted(el) {
    if (reduce() || !finePointer()) return
    const glare = document.createElement('span')
    glare.className = 'tilt-glare'
    el.appendChild(glare)
    let raf = 0
    let px = 0.5
    let py = 0.5
    const apply = () => {
      raf = 0
      el.style.setProperty('--ry', ((px - 0.5) * 12).toFixed(2) + 'deg')
      el.style.setProperty('--rx', (-(py - 0.5) * 9).toFixed(2) + 'deg')
      el.style.setProperty('--mx', (px * 100).toFixed(1) + '%')
      el.style.setProperty('--my', (py * 100).toFixed(1) + '%')
    }
    el._tilt = {
      enter(e) {
        if (e.pointerType && e.pointerType !== 'mouse') return
        el.classList.add('tilt-hot', 'tilt-active')
      },
      move(e) {
        if (e.pointerType && e.pointerType !== 'mouse') return
        const r = el.getBoundingClientRect()
        px = (e.clientX - r.left) / r.width
        py = (e.clientY - r.top) / r.height
        if (!raf) raf = requestAnimationFrame(apply)
      },
      leave() {
        el.classList.remove('tilt-hot', 'tilt-active')
        if (raf) cancelAnimationFrame(raf)
        raf = 0
        el.style.removeProperty('--rx')
        el.style.removeProperty('--ry')
      },
    }
    el.addEventListener('pointerenter', el._tilt.enter)
    el.addEventListener('pointermove', el._tilt.move)
    el.addEventListener('pointerleave', el._tilt.leave)
  },
  unmounted(el) {
    if (!el._tilt) return
    el.removeEventListener('pointerenter', el._tilt.enter)
    el.removeEventListener('pointermove', el._tilt.move)
    el.removeEventListener('pointerleave', el._tilt.leave)
  },
}

let observer = null
function getObserver() {
  if (observer) return observer
  observer = new IntersectionObserver(
    (entries) => {
      entries
        .filter((e) => e.isIntersecting)
        .forEach((e, i) => {
          e.target.style.animationDelay = `${i * 70}ms`
          e.target.classList.add('reveal-in')
          observer.unobserve(e.target)
        })
    },
    { threshold: 0.1, rootMargin: '0px 0px -5% 0px' },
  )
  return observer
}

export const vReveal = {
  mounted(el) {
    if (reduce() || !('IntersectionObserver' in window)) return
    el.classList.add('reveal')
    getObserver().observe(el)
    // safety net: never leave cards hidden
    setTimeout(() => el.classList.add('reveal-in'), 3500)
  },
  unmounted(el) {
    if (observer) observer.unobserve(el)
  },
}
