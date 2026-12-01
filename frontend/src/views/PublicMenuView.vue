<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useUiStore } from '@/stores/ui'
import { publicApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, uuid } from '@/utils/format'
import { rememberOrder } from '@/utils/publicOrders'
import AppIcon from '@/components/AppIcon.vue'
import PublicHeader from '@/components/PublicHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import ProductModal from '@/components/ProductModal.vue'
import AtmosphereBg from '@/components/AtmosphereBg.vue'
import { vTilt, vReveal } from '@/directives/motion'
import i18n from '@/i18n'

const route = useRoute()
const ui = useUiStore()
const t = (key) => i18n.global.t(key)

const token = computed(() => route.params.token || '')
const menu = ref(null)
const table = ref(null)
const loading = ref(true)
const error = ref('')
const activeCategory = ref('all')
const cart = ref([])
const customerName = ref('')
const phone = ref('')
const address = ref('')
const note = ref('')
const orderType = ref(token.value ? 'dine_in' : 'takeaway')
const submitting = ref(false)
const orderStatus = ref(null)
const orderUuid = ref('')
const pollTimer = ref(null)
const currency = ref('UZS')
const selected = ref(null)
const heroEl = ref(null)
const cartOpen = ref(false)
const tables = ref([])
const selectedTableId = ref('')
const menuSlug = ref('')
const canDineIn = computed(() => Boolean(token.value || tables.value.length))

const allProducts = computed(() => (menu.value?.categories || []).flatMap((category) => category.products))
const productsById = computed(() => Object.fromEntries(allProducts.value.map((product) => [product.id, product])))
const cartRows = computed(() =>
  cart.value
    .map((row) => {
      const product = productsById.value[row.id]
      if (!product) return null
      return { ...row, product, lineTotal: Number(product.price) * row.quantity }
    })
    .filter(Boolean),
)
const total = computed(() => cartRows.value.reduce((sum, row) => sum + row.lineTotal, 0))
const cartCount = computed(() => cart.value.reduce((sum, row) => sum + row.quantity, 0))
const categories = computed(() => {
  if (!menu.value) return []
  if (activeCategory.value === 'all') return menu.value.categories
  return menu.value.categories.filter((category) => category.id === activeCategory.value)
})
const terminal = ['completed', 'cancelled']
const headerSubtitle = computed(() => {
  const parts = []
  if (menu.value?.restaurant?.address) parts.push(menu.value.restaurant.address)
  if (table.value) parts.push(`${t('public.table')} №${table.value.number}`)
  return parts.join(' · ')
})

function changeQuantity(product, delta) {
  const row = cart.value.find((item) => item.id === product.id)
  if (!row) {
    if (delta > 0 && product.is_available) cart.value.push({ id: product.id, quantity: 1 })
    return
  }
  row.quantity += delta
  if (row.quantity <= 0) cart.value = cart.value.filter((item) => item.id !== product.id)
}

function add(product) {
  if (!product.is_available) return
  changeQuantity(product, 1)
}

function quantityOf(productId) {
  const row = cart.value.find((item) => item.id === productId)
  return row ? row.quantity : 0
}

function increment(row, delta) {
  changeQuantity(row.product, delta)
}

function saveCart() {
  try {
    localStorage.setItem(`r3d.public.cart.${token.value}`, JSON.stringify(cart.value))
  } catch (err) {
    /* ignore */
  }
}

function restoreCart() {
  try {
    const saved = JSON.parse(localStorage.getItem(`r3d.public.cart.${token.value}`) || '[]')
    const ids = new Set(allProducts.value.map((product) => product.id))
    cart.value = saved.filter((row) => ids.has(row.id))
  } catch (err) {
    cart.value = []
  }
}

watch(cart, saveCart, { deep: true })

async function loadTables() {
  try {
    const { data } = await publicApi.tables(menuSlug.value ? { slug: menuSlug.value } : {})
    tables.value = data.results || []
  } catch (err) {
    tables.value = []
  }
}

function openCart() {
  cartOpen.value = true
}

function closeCart() {
  cartOpen.value = false
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const querySlug = new URLSearchParams(window.location.search).get('slug')
    const { data } = await publicApi.menu({ lang: ui.lang, ...(querySlug ? { slug: querySlug } : {}) })
    menu.value = data
    menuSlug.value = querySlug || data.restaurant?.slug || ''
    currency.value = data.restaurant.currency || 'UZS'
    if (token.value) {
      const response = await publicApi.table(token.value)
      table.value = response.data.table
      orderType.value = 'dine_in'
    } else {
      await loadTables()
      orderType.value = tables.value.length ? 'dine_in' : 'takeaway'
    }
    restoreCart()
  } catch (err) {
    error.value = t(errorKey(err))
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (!cart.value.length || submitting.value) return
  const dineIn = orderType.value === 'dine_in'
  if (!dineIn && !customerName.value.trim()) return ui.toast(t('public.validationName'), 'error')
  if (!dineIn && phone.value.replace(/\D/g, '').length < 7) {
    return ui.toast(t('public.validationPhone'), 'error')
  }
  if (orderType.value === 'delivery' && !address.value.trim()) {
    return ui.toast(t('public.validationAddress'), 'error')
  }
  if (dineIn && !token.value && !selectedTableId.value) {
    return ui.toast(t('public.selectTable'), 'error')
  }
  submitting.value = true
  try {
    const id = uuid()
    const payload = {
      client_uuid: id,
      type: orderType.value,
      customer_name: customerName.value.trim(),
      phone: phone.value.trim(),
      note: note.value.trim(),
      items: cart.value.map((row) => ({ product: row.id, quantity: row.quantity })),
    }
    if (menuSlug.value) payload.slug = menuSlug.value
    if (dineIn && token.value) payload.table_token = token.value
    if (dineIn && !token.value && selectedTableId.value) payload.table_id = selectedTableId.value
    if (orderType.value === 'delivery') payload.address = address.value.trim()
    const { data } = await publicApi.order(payload)
    orderUuid.value = data.client_uuid || id
    orderStatus.value = data.order
    rememberOrder(orderUuid.value)
    cartOpen.value = true
    cart.value = []
    saveCart()
    try {
      if (token.value) localStorage.setItem(`r3d.public.last.${token.value}`, orderUuid.value)
    } catch (err) {
      /* ignore */
    }
    startPolling()
  } catch (err) {
    ui.toast(t(errorKey(err)), 'error')
  } finally {
    submitting.value = false
  }
}

async function poll() {
  if (!orderUuid.value) return
  try {
    const { data } = await publicApi.status(orderUuid.value)
    orderStatus.value = data
    if (terminal.includes(data.status)) stopPolling()
  } catch (err) {
    /* keep polling while the guest is on the page */
  }
}

function startPolling() {
  stopPolling()
  pollTimer.value = setInterval(poll, 8000)
}

function stopPolling() {
  if (pollTimer.value) clearInterval(pollTimer.value)
  pollTimer.value = null
}

function onHeroMove(e) {
  const el = heroEl.value
  if (!el || !(window.matchMedia && matchMedia('(hover: hover) and (pointer: fine)').matches)) return
  const r = el.getBoundingClientRect()
  el.style.setProperty('--hx', Math.max(-1, Math.min(1, ((e.clientX - r.left) / r.width - 0.5) * 2)).toFixed(3))
  el.style.setProperty('--hy', Math.max(-1, Math.min(1, ((e.clientY - r.top) / r.height - 0.5) * 2)).toFixed(3))
}
function onHeroLeave() {
  heroEl.value?.style.setProperty('--hx', 0)
  heroEl.value?.style.setProperty('--hy', 0)
}
let scrollRaf = 0
function onPageScroll() {
  if (scrollRaf) return
  scrollRaf = requestAnimationFrame(() => {
    scrollRaf = 0
    heroEl.value?.style.setProperty('--hs', Math.min(window.scrollY, 600).toFixed(0))
  })
}
function scrollToMenu() {
  document.getElementById('menu-list')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function orderMore() {
  stopPolling()
  orderStatus.value = null
  orderUuid.value = ''
  try {
    localStorage.removeItem(`r3d.public.last.${token.value}`)
  } catch (err) {
    /* ignore */
  }
}

watch(cartOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})

function onKeydown(event) {
  if (event.key === 'Escape' && cartOpen.value) closeCart()
}

watch(
  () => ui.lang,
  () => load(),
)

watch(
  () => ui.theme,
  () => ui.applyTheme(),
)

onMounted(async () => {
  window.addEventListener('scroll', onPageScroll, { passive: true })
  window.addEventListener('keydown', onKeydown)
  ui.applyTheme()
  await load()
  try {
    const last = localStorage.getItem(`r3d.public.last.${token.value}`)
    if (last) {
      orderUuid.value = last
      await poll()
      if (orderStatus.value && !terminal.includes(orderStatus.value.status)) startPolling()
    }
  } catch (err) {
    /* ignore */
  }
})

onUnmounted(() => {
  stopPolling()
  window.removeEventListener('scroll', onPageScroll)
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<template>
  <div class="menu-page">
    <AtmosphereBg />
    <PublicHeader :title="menu?.restaurant?.name || $t('appName')" :subtitle="headerSubtitle" :logo="menu?.restaurant?.logo || ''" />

    <div v-if="loading" class="menu-empty">{{ $t('public.loading') }}</div>
    <div v-else-if="error" class="menu-empty">{{ error }}</div>
    <div v-else-if="menu" class="menu-body">
      <main>
        <section ref="heroEl" class="hero-fit" @pointermove="onHeroMove" @pointerleave="onHeroLeave">
          <div class="hero-fit-copy">
            <span class="hero-fit-kicker">{{ $t('public.hero.kicker') }}</span>
            <h1>{{ menu.restaurant?.name || $t('appName') }}</h1>
            <p>{{ $t('public.hero.subtitle') }}</p>
            <div class="hero-fit-actions">
              <button class="btn btn-primary" type="button" @click="scrollToMenu">{{ $t('public.hero.order') }}</button>
              <RouterLink class="hero-fit-ghost" to="/reserve">{{ $t('public.navReserve') }}</RouterLink>
            </div>
            <ul class="hero-fit-meta">
              <li>{{ $t('public.hero.b1') }}</li>
              <li>{{ $t('public.hero.b2') }}</li>
              <li>{{ $t('public.hero.b3') }}</li>
            </ul>
          </div>
          <div class="hero-fit-brand hero-fit-logo hero-stage">
            <div class="hb-layer l1" aria-hidden="true">
              <span class="hb-ring r1"></span><span class="hb-ring r2"></span><span class="hb-ring r3"></span>
            </div>
            <div class="hb-layer l2 stage-glow" aria-hidden="true"></div>
            <div class="hb-layer l3 hero-logo-layer">
              <img
                class="hero-brand-logo"
                :src="menu?.restaurant?.logo || '/restoran3d-logo.png'"
                :alt="menu?.restaurant?.name || 'Restoran logo'"
              />
              <span class="hero-logo-caption">EST. · PREMIUM RESTAURANT</span>
            </div>
            <span class="stage-shine" aria-hidden="true"></span>
          </div>
        </section>

        <div v-if="!token" class="info-box" style="margin-bottom: 14px">{{ $t('public.pickTableHint') }}</div>

        <div id="menu-list" class="food-section-head">
          <div>
            <span class="food-kicker">MENU</span>
            <h2>{{ $t('public.menuTitle') }}</h2>
          </div>
        </div>
        <div class="menu-cats food-categories">
          <button type="button" class="menu-cat" :class="{ 'is-active': activeCategory === 'all' }" @click="activeCategory = 'all'">
            {{ $t('pos.allCategories') }}
          </button>
          <button
            v-for="category in menu.categories"
            :key="category.id"
            type="button"
            class="menu-cat"
            :class="{ 'is-active': activeCategory === category.id }"
            @click="activeCategory = category.id"
          >
            {{ category.name }}
          </button>
        </div>

        <section v-for="category in categories" :key="category.id" class="food-category">
          <h3 class="food-category-title">{{ category.name }}</h3>
          <div class="product-grid">
            <article
              v-for="(product, index) in category.products"
              :key="product.id"
              v-tilt
              v-reveal
              class="food-card"
              :class="{ 'is-off': !product.is_available }"
              :style="{ '--i': index % 8 }"
            >
              <span v-if="!product.is_available" class="food-card-badge is-off">{{ $t('public.unavailable') }}</span>
              <button v-if="product.model_3d_url" class="model-chip" type="button" @click.stop="selected = product">🧊 3D</button>
              <div class="ff-media" role="button" tabindex="0" @click="selected = product" @keydown.enter="selected = product">
                <img v-if="product.image_url" :src="product.image_url" :alt="product.name" loading="lazy" />
                <div v-else class="ff-noimg">🍽️</div>
              </div>
              <div class="info">
                <h3>{{ product.name }}</h3>
                <p>{{ product.description }}</p>
                <span class="price">{{ money(product.price, currency, ui.lang) }}</span>
                <div v-if="quantityOf(product.id)" class="food-qty">
                  <button type="button" :aria-label="'−'" @click="changeQuantity(product, -1)">−</button>
                  <span>{{ quantityOf(product.id) }}</span>
                  <button type="button" :aria-label="'+'" @click="changeQuantity(product, 1)">+</button>
                </div>
                <button
                  v-else
                  type="button"
                  class="btn btn-primary"
                  :disabled="!product.is_available"
                  @click="add(product)"
                >
                  <AppIcon name="plus" :size="14" /> {{ product.is_available ? $t('public.addToCart') : $t('public.unavailable') }}
                </button>
              </div>
            </article>
          </div>
        </section>
      </main>

      <div v-if="cartOpen" class="cart-backdrop" @click="closeCart" />
      <aside class="menu-cart" :class="{ 'is-open': cartOpen }">
        <div class="cart-head">
          <h3>{{ $t('public.cart') }} <span class="muted small">({{ cartCount }})</span></h3>
          <button class="cart-close" type="button" :aria-label="$t('common.close')" @click="closeCart">
            <AppIcon name="close" :size="18" />
          </button>
        </div>

        <div v-if="orderStatus" class="card-body">
          <div class="pos-success" style="padding: 12px 4px">
            <span class="success-mark"><AppIcon name="check" :size="24" /></span>
            <h3>{{ $t('public.successTitle') }}</h3>
            <p>{{ $t('public.successHint') }}</p>
          </div>
          <div class="detail-list">
            <div class="detail-row"><span>{{ $t('public.orderNumber') }}</span><span>#{{ orderStatus.number }}</span></div>
            <div class="detail-row"><span>{{ $t('public.status') }}</span><StatusBadge :status="orderStatus.status" /></div>
            <div class="detail-row"><span>{{ $t('public.orderTypeLabel') }}</span><span>{{ $t(`orderType.${orderStatus.type}`) }}</span></div>
            <div class="detail-row"><span>{{ $t('public.cartTotal') }}</span><span>{{ money(orderStatus.total, currency, ui.lang) }}</span></div>
          </div>
          <button class="btn btn-secondary btn-block mt-sm" type="button" @click="orderMore">{{ $t('public.orderMore') }}</button>
          <RouterLink class="btn btn-ghost btn-block mt-sm" to="/my-orders">{{ $t('public.myOrders') }}</RouterLink>
        </div>

        <template v-else>
          <div class="cart-body">
            <div v-if="!cartRows.length" class="cart-empty">{{ $t('public.emptyCart') }}</div>
            <div v-for="row in cartRows" :key="row.id" class="cart-row">
              <div class="cart-thumb">{{ row.product.name.slice(0, 2) }}</div>
              <div class="cart-main">
                <div class="cart-name">{{ row.product.name }}</div>
                <div class="cart-price">{{ money(row.product.price, currency, ui.lang) }}</div>
                <div class="cart-controls">
                  <div class="qty">
                    <button type="button" @click="increment(row, -1)">−</button>
                    <span>{{ row.quantity }}</span>
                    <button type="button" @click="increment(row, 1)">+</button>
                  </div>
                </div>
              </div>
              <div class="cart-line">{{ money(row.lineTotal, currency, ui.lang) }}</div>
            </div>
          </div>
          <div class="cart-foot">
            <div class="order-type-picker">
              <button
                v-if="canDineIn"
                type="button"
                :class="{ 'is-active': orderType === 'dine_in' }"
                @click="orderType = 'dine_in'"
              >
                {{ $t('public.dineIn') }}
              </button>
              <button type="button" :class="{ 'is-active': orderType === 'takeaway' }" @click="orderType = 'takeaway'">
                {{ $t('public.takeaway') }}
              </button>
              <button type="button" :class="{ 'is-active': orderType === 'delivery' }" @click="orderType = 'delivery'">
                {{ $t('public.delivery') }}
              </button>
            </div>
            <div v-if="orderType === 'dine_in' && !token" class="table-pick">
              <select v-model="selectedTableId" class="select" :aria-label="$t('public.selectTable')">
                <option value="">{{ $t('public.selectTable') }}</option>
                <option v-for="item in tables" :key="item.id" :value="item.id">
                  №{{ item.number }}{{ item.seats ? ` · ${item.seats} ${$t('public.seats')}` : '' }}
                </option>
              </select>
            </div>
            <div v-else-if="orderType === 'dine_in' && table" class="table-pick is-static">
              <AppIcon name="table" :size="16" /> {{ $t('public.table') }} №{{ table.number }}
            </div>
            <input v-model="customerName" class="input" :placeholder="$t('public.namePlaceholder')" />
            <input v-model="phone" class="input" :placeholder="$t('public.phonePlaceholder')" inputmode="tel" />
            <input
              v-if="orderType === 'delivery'"
              v-model="address"
              class="input"
              :placeholder="$t('public.addressPlaceholder')"
            />
            <input v-model="note" class="input" :placeholder="$t('public.note')" />
            <div class="cart-total">
              <span>{{ $t('public.cartTotal') }}</span>
              <strong>{{ money(total, currency, ui.lang) }}</strong>
            </div>
            <button
              type="button"
              class="btn btn-primary btn-block"
              :disabled="!cart.length || submitting"
              @click="submit"
            >
              {{ submitting ? $t('public.sending') : $t('public.submitOrder') }}
            </button>
          </div>
        </template>
      </aside>

      <button class="cart-fab" type="button" :aria-label="$t('public.cart')" @click="openCart">
        <AppIcon name="cart" :size="24" />
        <span class="cart-fab-count">{{ cartCount }}</span>
      </button>
    </div>

    <footer class="menu-foot">{{ $t('public.poweredBy') }}</footer>

    <ProductModal
      v-if="selected"
      :product="selected"
      :currency="currency"
      @close="selected = null"
      @add="(p) => { add(p); selected = null }"
    />
  </div>
</template>

<style scoped>
.menu-body {
  grid-template-columns: minmax(0, 1fr);
  padding-bottom: 100px;
}
.cart-backdrop {
  position: fixed;
  inset: 0;
  z-index: 65;
  background: rgba(14, 9, 5, 0.55);
  backdrop-filter: blur(2px);
}
.menu-cart {
  position: fixed;
  top: 0;
  right: 0;
  z-index: 70;
  width: min(400px, 94vw);
  height: 100dvh;
  max-height: 100dvh;
  display: block;
  overflow-y: auto;
  border-radius: 0;
  border-left: 1px solid var(--border);
  background: var(--surface);
  transform: translateX(103%);
  transition: transform 0.28s ease, visibility 0.28s;
  visibility: hidden;
}
.menu-cart.is-open {
  transform: translateX(0);
  visibility: visible;
  box-shadow: -24px 0 48px rgba(0, 0, 0, 0.3);
}
.cart-close {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 1px solid var(--border);
  border-radius: 9px;
  background: var(--surface-2);
  color: var(--text-soft);
  cursor: pointer;
}
.table-pick {
  display: grid;
  gap: 6px;
}
.table-pick.is-static {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  border-radius: 9px;
  background: var(--surface-3);
  font-size: 12.5px;
  font-weight: 600;
}
.cart-fab {
  position: fixed;
  right: 18px;
  bottom: 18px;
  z-index: 60;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  width: 64px;
  height: 64px;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 50%;
  background: var(--primary);
  color: #fff;
  box-shadow: 0 14px 30px rgba(0, 0, 0, 0.32);
  cursor: pointer;
  transition: transform 0.15s ease;
}
.cart-fab:active {
  transform: scale(0.95);
}
.cart-fab-count {
  min-width: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.32);
  font-size: 11px;
  font-weight: 800;
  line-height: 16px;
  text-align: center;
}
@media (max-width: 720px) {
  .cart-fab {
    right: 14px;
    bottom: calc(14px + env(safe-area-inset-bottom, 0px));
  }
}
</style>
