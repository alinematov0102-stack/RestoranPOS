<script setup>
// Fixed "restaurant atmosphere" backdrop: glowing orbs, rings and drifting light dust.
// Layers move at different speeds on scroll and with the pointer (parallax).
import { onMounted, onUnmounted, ref } from 'vue'

const root = ref(null)
const dust = Array.from({ length: 22 }, (_, i) => ({
  left: (i * 53) % 100,
  size: 3 + (i % 4) * 2,
  delay: -(i * 1.9),
  dur: 16 + (i % 5) * 5,
  depth: 0.04 + (i % 5) * 0.03,
}))

let raf = 0
let sy = 0
let mx = 0
let my = 0
let active = false

function frame() {
  raf = 0
  const el = root.value
  if (!el) return
  el.style.setProperty('--sy', sy.toFixed(1))
  el.style.setProperty('--mx', mx.toFixed(3))
  el.style.setProperty('--my', my.toFixed(3))
}
function schedule() {
  if (!raf) raf = requestAnimationFrame(frame)
}
function onScroll() {
  sy = window.scrollY
  schedule()
}
function onMove(e) {
  mx = (e.clientX / window.innerWidth - 0.5) * 2
  my = (e.clientY / window.innerHeight - 0.5) * 2
  schedule()
}

onMounted(() => {
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
  active = true
  window.addEventListener('scroll', onScroll, { passive: true })
  if (window.matchMedia?.('(hover: hover) and (pointer: fine)').matches) {
    window.addEventListener('pointermove', onMove, { passive: true })
  }
  onScroll()
})
onUnmounted(() => {
  if (!active) return
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('pointermove', onMove)
  if (raf) cancelAnimationFrame(raf)
})
</script>

<template>
  <div ref="root" class="atmo" aria-hidden="true">
    <i class="atmo-orb o1"></i>
    <i class="atmo-orb o2"></i>
    <i class="atmo-orb o3"></i>
    <i class="atmo-wine w1"></i>
    <i class="atmo-arch a1"></i>
    <i class="atmo-arch a2"></i>
    <i class="atmo-ring r1"></i>
    <i class="atmo-ring r2"></i>
    <i class="atmo-steam s1"></i>
    <i class="atmo-steam s2"></i>
    <i class="atmo-steam s3"></i>
    <i
      v-for="(d, i) in dust"
      :key="i"
      class="atmo-dust"
      :style="{ left: d.left + '%', width: d.size + 'px', height: d.size + 'px', animationDelay: d.delay + 's', animationDuration: d.dur + 's', '--depth': d.depth }"
    ></i>
    <i class="atmo-grain"></i>
  </div>
</template>
