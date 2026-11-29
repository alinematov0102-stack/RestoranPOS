<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'
import { menuApi, orderApi, tableApi } from '@/api'
import { errorKey } from '@/api/http'
import { money, number, uuid, debounce } from '@/utils/format'
import { printBlob } from '@/utils/print'
import PageHeader from '@/components/PageHeader.vue'
import ModalDialog from '@/components/ModalDialog.vue'
import AppIcon from '@/components/AppIcon.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import i18n from '@/i18n'
import { useRealtimeStore } from '@/stores/realtime'

const auth = useAuthStore()
const ui = useUiStore()
const realtime = useRealtimeStore()
const t = (key) => i18n.global.t(key)

const products = ref([])
const categories = ref([])
const tables = ref([])
const loading = ref(true)
const search = ref('')
const activeCategory = ref('all')
const cart = ref([])
const orderType = ref('dine_in')
const tableId = ref(null)
const customerName = ref('')
const phone = ref('')
const address = ref('')
const note = ref('')
const discountPercent = ref(0)
const deliveryFee = ref(0)
const clientUuid = ref(uuid())
const submitting = ref(false)
const lastOrder = ref(null)
const payOpen = ref(false)
const paying = ref(false)
const payMethod = ref('cash')
const received = ref(0)
const completeOrder = ref(true)

const storageKey = computed(() => `r3d.pos.cart.${auth.user?.id || 'guest'}`)
const currency = computed(() => auth.settings.currency || 'UZS')
const serviceFeePercent = computed(() => Number(auth.settings.service_fee_percent || 0))

const filteredProducts = computed(() => {
  const query = search.value.trim().toLowerCase()
  return products.value.filter((product) => {
    if (activeCategory.value !== 'all' && String(product.category) !== String(activeCategory.value)) return false
    if (!query) return true
    const name = (product.names?.[ui.lang] || product.names?.uz || product.name || '').toLowerCase()
    return name.includes(query)
  })
})

const productsById = computed(() => Object.fromEntries(products.value.map((product) => [product.id, product])))
const cartRows = computed(() =>
  cart.value
    .map((row) => {
      const product = productsById.value[row.id]
      if (!product) return null
      return { ...row, product, lineTotal: Number(product.price) * row.quantity }
    })
    .filter(Boolean),
)
const subtotal = computed(() => cartRows.value.reduce((sum, row) => sum + row.lineTotal, 0))
const discount = computed(() => Math.min(subtotal.value, (subtotal.value * Number(discountPercent.value || 0)) / 100))
const serviceFee = computed(() => (orderType.value === 'dine_in' ? (subtotal.value * serviceFeePercent.value) / 100 : 0))
const delivery = computed(() => (orderType.value === 'delivery' ? Number(deliveryFee.value || 0) : 0))
const total = computed(() => Math.max(0, subtotal.value - discount.value + serviceFee.value + delivery.value))
const cartCount = computed(() => cart.value.reduce((sum, row) => sum + row.quantity, 0))
const change = computed(() => Math.max(0, Number(received.value || 0) - Number(lastOrder.value?.total || total.value)))

function productName(product) {
  return product.names?.[ui.lang] || product.names?.uz || product.name
}

function changeQuantity(product, delta) {
  const row = cart.value.find((item) => item.id === product.id)
  if (!row) {
    if (delta > 0 && product.is_available) cart.value.push({ id: product.id, quantity: 1, note: '' })
    return
  }
  row.quantity += delta
  if (row.quantity <= 0) cart.value = cart.value.filter((item) => item.id !== product.id)
}

function addToCart(product) {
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

function removeRow(row) {
  cart.value = cart.value.filter((item) => item.id !== row.id)
}

function clearCart() {
  cart.value = []
  discountPercent.value = 0
  note.value = ''
  deliveryFee.value = 0
  tableId.value = null
  customerName.value = ''
  phone.value = ''
  address.value = ''
  clientUuid.value = uuid()
  persist()
}

function persist() {
  try {
    localStorage.setItem(
      storageKey.value,
      JSON.stringify({
        items: cart.value,
        orderType: orderType.value,
        tableId: tableId.value,
        customerName: customerName.value,
        phone: phone.value,
        address: address.value,
        note: note.value,
        discountPercent: discountPercent.value,
      }),
    )
  } catch (error) {
    /* storage may be blocked */
  }
}

const persistDebounced = debounce(persist, 300)
watch([cart, orderType, tableId, customerName, phone, address, note, discountPercent], persistDebounced, { deep: true })

function selectTable(table) {
  tableId.value = table.id
}

async function load() {
  loading.value = true
  try {
    const [productsResponse, categoriesResponse, tablesResponse] = await Promise.all([
      menuApi.compactProducts(),
      menuApi.categories({ active: 1 }),
      tableApi.list(),
    ])
    products.value = productsResponse.data.results || productsResponse.data
    categories.value = categoriesResponse.data.results || categoriesResponse.data
    tables.value = tablesResponse.data.results || tablesResponse.data
    restoreCart()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    loading.value = false
  }
}

function restoreCart() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey.value) || 'null')
    if (!saved) return
    const ids = new Set(products.value.map((product) => product.id))
    cart.value = (saved.items || []).filter((item) => ids.has(item.id))
    orderType.value = saved.orderType || 'dine_in'
    tableId.value = saved.tableId || null
    customerName.value = saved.customerName || ''
    phone.value = saved.phone || ''
    address.value = saved.address || ''
    note.value = saved.note || ''
    discountPercent.value = saved.discountPercent || 0
    if (cart.value.length) ui.toast(t('common.saved'), 'success', 1600)
  } catch (error) {
    /* ignore malformed storage */
  }
}

async function submitOrder() {
  if (submitting.value) return
  if (!ui.online) return ui.toast(t('pos.offlineWarning'), 'error')
  if (!cart.value.length) return ui.toast(t('pos.emptyCartError'), 'error')
  if (orderType.value === 'dine_in' && !tableId.value) return ui.toast(t('pos.selectTableFirst'), 'error')
  if (orderType.value === 'delivery' && !address.value.trim()) return ui.toast(t('pos.addressRequired'), 'error')
  submitting.value = true
  try {
    const { data } = await orderApi.create({
      client_uuid: clientUuid.value,
      type: orderType.value,
      table: tableId.value,
      customer_name: customerName.value.trim(),
      phone: phone.value.trim(),
      address: address.value.trim(),
      note: note.value.trim(),
      discount_percent: Number(discountPercent.value || 0),
      delivery_fee: Number(delivery.value || 0),
      items: cart.value.map((row) => ({ product: row.id, quantity: row.quantity, note: row.note || '' })),
    })
    lastOrder.value = data
    cart.value = []
    clientUuid.value = uuid()
    persist()
    ui.toast(t('pos.successTitle'), 'success')
    await loadTables()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    submitting.value = false
  }
}

async function loadTables() {
  try {
    const { data } = await tableApi.list()
    tables.value = data.results || data
  } catch (error) {
    /* table list refresh is best-effort */
  }
}

function openPay() {
  if (!lastOrder.value || lastOrder.value.payment_status === 'paid') return
  payMethod.value = 'cash'
  received.value = Number(lastOrder.value.total)
  completeOrder.value = true
  payOpen.value = true
}

watch(payMethod, (method) => {
  if (method !== 'cash' && lastOrder.value) received.value = Number(lastOrder.value.total)
})

async function submitPay() {
  if (!lastOrder.value || paying.value) return
  paying.value = true
  try {
    const { data } = await orderApi.pay(lastOrder.value.id, {
      method: payMethod.value,
      received: payMethod.value === 'cash' ? Number(received.value || 0) : Number(lastOrder.value.total),
      complete: completeOrder.value,
    })
    lastOrder.value = data
    payOpen.value = false
    ui.toast(t('pos.paymentDone'), 'success')
    loadTables()
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  } finally {
    paying.value = false
  }
}

async function printReceipt() {
  if (!lastOrder.value) return
  try {
    const { data } = await orderApi.receiptBlob(lastOrder.value.id, ui.lang)
    printBlob(data)
  } catch (error) {
    ui.toast(t(errorKey(error)), 'error')
  }
}

function newOrder() {
  lastOrder.value = null
  activeCategory.value = 'all'
  search.value = ''
  clearCart()
}

watch(
  () => realtime.ordersRevision,
  () => {
    if (!payOpen.value) loadTables()
  },
)

onMounted(load)
</script>

<template>
  <div>
    <PageHeader :title="$t('pos.title')" :subtitle="$t('pos.subtitle')">
      <template #actions>
        <span class="badge" :class="ui.online ? 'is-completed' : 'is-cancelled'">
          {{ ui.online ? $t('common.online') : $t('common.offline') }}
        </span>
      </template>
    </PageHeader>

    <div class="pos-layout">
      <section class="pos-menu">
        <div class="pos-toolbar">
          <div class="search-box" style="flex: 1">
            <AppIcon name="search" :size="16" />
            <input v-model="search" class="input" :placeholder="$t('pos.searchPlaceholder')" />
          </div>
          <span class="muted small">{{ filteredProducts.length }} {{ $t('pos.items') }}</span>
        </div>
        <div class="chips">
          <button type="button" class="chip" :class="{ 'is-active': activeCategory === 'all' }" @click="activeCategory = 'all'">
            {{ $t('pos.allCategories') }}
          </button>
          <button
            v-for="category in categories"
            :key="category.id"
            type="button"
            class="chip"
            :class="{ 'is-active': String(activeCategory) === String(category.id) }"
            @click="activeCategory = category.id"
          >
            {{ category.names?.[ui.lang] || category.names?.uz || category.name }}
          </button>
        </div>

        <div v-if="loading" class="product-grid">
          <div v-for="n in 8" :key="n" class="product-card" style="min-height: 172px; opacity: 0.5" />
        </div>
        <div v-else-if="!filteredProducts.length" class="empty-state card">
          <div class="empty-icon"><AppIcon name="products" :size="20" /></div>
          <strong>{{ $t('pos.noProducts') }}</strong>
        </div>
        <div v-else class="product-grid">
          <div
            v-for="product in filteredProducts"
            :key="product.id"
            class="product-card"
            :class="{ 'is-off': !product.is_available, 'is-selected': quantityOf(product.id) > 0 }"
            role="button"
            :tabindex="product.is_available ? 0 : -1"
            :aria-label="productName(product)"
            @click="addToCart(product)"
            @keydown.enter.prevent="addToCart(product)"
            @keydown.space.prevent="addToCart(product)"
          >
            <div class="product-thumb">
              <img v-if="product.image_url" :src="product.image_url" :alt="productName(product)" loading="lazy" />
              <span v-else>{{ productName(product).slice(0, 2).toUpperCase() }}</span>
              <div v-if="quantityOf(product.id)" class="thumb-qty" @click.stop>
                <button type="button" aria-label="−" @click.stop="changeQuantity(product, -1)">−</button>
                <span>{{ quantityOf(product.id) }}</span>
                <button type="button" aria-label="+" @click.stop="changeQuantity(product, 1)">+</button>
              </div>
            </div>
            <div class="product-info">
              <span class="product-cat">{{ categories.find((c) => c.id === product.category)?.name || '' }}</span>
              <span class="product-name">{{ productName(product) }}</span>
              <span class="product-price">{{ money(product.price, currency, ui.lang) }}</span>
            </div>
          </div>
        </div>
      </section>

      <aside class="pos-cart">
        <div class="cart-head">
          <h3>{{ $t('pos.cart') }} <span class="muted small">({{ cartCount }})</span></h3>
          <button v-if="cart.length" class="link-btn" type="button" @click="clearCart">{{ $t('pos.clearCart') }}</button>
        </div>

        <div v-if="lastOrder" class="pos-success">
          <span class="success-mark"><AppIcon name="check" :size="26" /></span>
          <h3>{{ $t('pos.successTitle') }}</h3>
          <p>{{ $t('pos.successHint') }}</p>
          <div class="detail-list full mt-sm">
            <div class="detail-row"><span>{{ $t('pos.orderNumber') }}</span><span>#{{ lastOrder.number }}</span></div>
            <div class="detail-row"><span>{{ $t('common.total') }}</span><span>{{ money(lastOrder.total, currency, ui.lang) }}</span></div>
            <div class="detail-row"><span>{{ $t('common.status') }}</span><span><StatusBadge :status="lastOrder.status" /></span></div>
            <div class="detail-row"><span>{{ $t('orders.payment') }}</span><span><StatusBadge :status="lastOrder.payment_status" group="paymentStatus" /></span></div>
          </div>
          <div class="row wrap mt-sm" style="justify-content: center">
            <button v-if="lastOrder.payment_status !== 'paid'" type="button" class="btn btn-primary" @click="openPay">
              <AppIcon name="finance" :size="16" /> {{ $t('pos.pay') }}
            </button>
            <button type="button" class="btn btn-secondary" @click="printReceipt">
              <AppIcon name="print" :size="16" /> {{ $t('pos.receipt') }}
            </button>
            <button type="button" class="btn btn-ghost" @click="newOrder">{{ $t('pos.newOrder') }}</button>
          </div>
        </div>

        <template v-else>
          <div class="cart-body">
            <div v-if="!cartRows.length" class="cart-empty">
              <AppIcon name="cart" :size="28" />
              <div><strong>{{ $t('pos.emptyCart') }}</strong></div>
              <span>{{ $t('pos.emptyCartHint') }}</span>
            </div>
            <div v-for="row in cartRows" :key="row.id" class="cart-row">
              <div class="cart-thumb">
                <img v-if="row.product.image_url" :src="row.product.image_url" alt="" loading="lazy" />
                <span v-else>{{ productName(row.product).slice(0, 2).toUpperCase() }}</span>
              </div>
              <div class="cart-main">
                <div class="cart-name">{{ productName(row.product) }}</div>
                <div class="cart-price">{{ money(row.product.price, currency, ui.lang) }}</div>
                <div class="cart-controls">
                  <div class="qty">
                    <button type="button" @click="increment(row, -1)" aria-label="-">−</button>
                    <span>{{ row.quantity }}</span>
                    <button type="button" @click="increment(row, 1)" aria-label="+">+</button>
                  </div>
                  <button type="button" class="link-btn danger-text" @click="removeRow(row)">
                    {{ $t('common.remove') }}
                  </button>
                </div>
                <input v-model="row.note" class="cart-note" :placeholder="$t('pos.itemNote')" />
              </div>
              <div class="cart-line">{{ money(row.lineTotal, currency, ui.lang) }}</div>
            </div>
          </div>

          <div class="cart-foot">
            <div class="pos-customer">
              <div class="segmented" style="width: 100%">
                <button
                  v-for="type in ['dine_in', 'takeaway', 'delivery']"
                  :key="type"
                  type="button"
                  style="flex: 1"
                  :class="{ 'is-active': orderType === type }"
                  @click="orderType = type"
                >
                  {{ $t(`orderType.${type}`) }}
                </button>
              </div>

              <div v-if="orderType === 'dine_in'">
                <div class="label" style="margin-bottom: 5px">{{ $t('pos.table') }}</div>
                <div class="chips" style="flex-wrap: wrap">
                  <button
                    v-for="table in tables"
                    :key="table.id"
                    type="button"
                    class="chip"
                    :class="{ 'is-active': tableId === table.id }"
                    :title="table.active_order ? $t('pos.occupied') : $t('tableStatus.free')"
                    @click="selectTable(table)"
                  >
                    №{{ table.number }}
                    <span v-if="table.active_order" aria-hidden="true">•</span>
                  </button>
                </div>
              </div>

              <div v-if="orderType === 'delivery'" class="field">
                <input v-model="address" class="input" :placeholder="$t('pos.address')" />
                <input v-model.number="deliveryFee" type="number" min="0" class="input" :placeholder="$t('pos.deliveryFee')" />
              </div>

              <div class="row" style="gap: 6px">
                <input v-model="customerName" class="input" :placeholder="$t('pos.customerName')" style="flex: 1" />
                <input v-model="phone" class="input" :placeholder="$t('pos.phone')" style="width: 42%" inputmode="tel" />
              </div>
              <input v-model="note" class="input" :placeholder="$t('pos.notePlaceholder')" />
              <div class="row" style="gap: 6px">
                <label class="label" style="white-space: nowrap">{{ $t('pos.discountPercent') }}</label>
                <input v-model.number="discountPercent" type="number" min="0" max="100" class="input" style="width: 78px" />
                <span class="muted small" style="margin-left: auto">{{ $t('pos.serviceFee') }}: {{ number(serviceFee, ui.lang) }}</span>
              </div>
            </div>

            <div class="cart-total">
              <span>{{ $t('pos.total') }}</span>
              <strong>{{ money(total, currency, ui.lang) }}</strong>
            </div>
            <button
              type="button"
              class="btn btn-primary btn-block"
              :disabled="submitting || !cart.length || !ui.online"
              @click="submitOrder"
            >
              <AppIcon name="check" :size="16" />
              {{ submitting ? $t('pos.paying') : $t('pos.placeOrder') }}
            </button>
          </div>
        </template>
      </aside>
    </div>

    <ModalDialog v-if="payOpen" :title="$t('pos.payTitle')" size="sm" :closable="!paying" @close="payOpen = false">
      <div v-if="lastOrder">
        <div class="pay-summary">
          <div class="detail-row"><span>{{ $t('pos.orderNumber') }}</span><span>#{{ lastOrder.number }}</span></div>
          <div class="detail-row"><span>{{ $t('common.total') }}</span><span>{{ money(lastOrder.total, currency, ui.lang) }}</span></div>
          <div class="detail-row"><span>{{ $t('orders.paid') }}</span><span>{{ money(lastOrder.paid_amount, currency, ui.lang) }}</span></div>
        </div>

        <div class="pay-methods">
          <button type="button" class="pay-method" :class="{ 'is-active': payMethod === 'cash' }" @click="payMethod = 'cash'">
            {{ $t('paymentMethod.cash') }}
          </button>
          <button type="button" class="pay-method" :class="{ 'is-active': payMethod === 'card' }" @click="payMethod = 'card'">
            {{ $t('paymentMethod.card') }}
          </button>
        </div>

        <div v-if="payMethod === 'cash'" class="field mt">
          <label class="label">{{ $t('pos.received') }}</label>
          <input v-model.number="received" type="number" min="0" class="input" inputmode="numeric" />
          <div class="quick-cash">
            <button type="button" @click="received = Number(lastOrder.total)">{{ $t('pos.exactAmount') }}</button>
            <button type="button" @click="received = Math.ceil(Number(lastOrder.total) / 10000) * 10000">
              {{ money(Math.ceil(Number(lastOrder.total) / 10000) * 10000, currency, ui.lang) }}
            </button>
            <button type="button" @click="received = Math.ceil(Number(lastOrder.total) / 50000) * 50000">
              {{ money(Math.ceil(Number(lastOrder.total) / 50000) * 50000, currency, ui.lang) }}
            </button>
          </div>
          <div class="change-line"><span>{{ $t('pos.change') }}</span><strong>{{ money(change, currency, ui.lang) }}</strong></div>
        </div>

        <label class="switch mt">
          <input v-model="completeOrder" type="checkbox" />
          {{ $t('pos.completeOrder') }}
        </label>
      </div>
      <template #footer>
        <button type="button" class="btn btn-ghost" :disabled="paying" @click="payOpen = false">{{ $t('common.cancel') }}</button>
        <button type="button" class="btn btn-primary" :disabled="paying" @click="submitPay">
          {{ paying ? $t('common.loading') : $t('pos.pay') }}
        </button>
      </template>
    </ModalDialog>
  </div>
</template>
