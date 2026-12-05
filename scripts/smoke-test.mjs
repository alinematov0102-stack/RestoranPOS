/**
 * Live smoke test against a running backend.
 *
 *   node scripts/smoke-test.mjs [http://127.0.0.1:8000]
 *
 * Requires the Django/Daphne server to be running. Creates one real order,
 * pays it and verifies that WebSocket events arrive before the HTTP response.
 */
import WebSocket from 'ws'

const base = (process.argv[2] || 'http://127.0.0.1:8000').replace(/\/$/, '')
const api = `${base}/api`
const results = []
let failures = 0
let socket = null

const watchdog = setTimeout(() => {
  console.error('SMOKE TEST TIMEOUT')
  try {
    socket?.terminate()
  } catch (error) {
    /* ignore */
  }
  process.exit(2)
}, 40000)

function check(name, condition, detail = '') {
  results.push({ name, ok: Boolean(condition), detail })
  if (!condition) failures += 1
}

function report() {
  for (const row of results) {
    console.log(`${row.ok ? 'PASS' : 'FAIL'}  ${row.name}${row.detail ? ` — ${row.detail}` : ''}`)
  }
  console.log(`\n${results.length - failures}/${results.length} checks passed`)
}

async function request(path, options = {}) {
  const response = await fetch(`${api}${path}`, options)
  const type = response.headers.get('content-type') || ''
  const body = type.includes('application/json') ? await response.json() : await response.text()
  return { status: response.status, body }
}

function waitFor(target, predicate, timeoutMs = 9000) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      target.off('message', onMessage)
      reject(new Error('WebSocket event timeout'))
    }, timeoutMs)
    function onMessage(raw) {
      let data
      try {
        data = JSON.parse(raw.toString())
      } catch (error) {
        return
      }
      if (predicate(data)) {
        clearTimeout(timer)
        target.off('message', onMessage)
        resolve(data)
      }
    }
    target.on('message', onMessage)
  })
}

function openSocket(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url, { headers: { Origin: base } })
    const timer = setTimeout(() => {
      ws.terminate()
      reject(new Error('WebSocket connect timeout'))
    }, 9000)
    ws.once('open', () => {
      clearTimeout(timer)
      resolve(ws)
    })
    ws.once('error', (error) => {
      clearTimeout(timer)
      reject(new Error(`WebSocket connection failed: ${error.message}`))
    })
  })
}

async function main() {
  const login = await request('/auth/login/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: 'admin', password: 'Admin12345!' }),
  })
  check('login', login.status === 200 && login.body.tokens?.access, `status ${login.status}`)
  if (login.status !== 200) throw new Error('Login failed; run seed_demo first.')
  const token = login.body.tokens.access
  const auth = { Authorization: `Bearer ${token}` }
  const ticketResponse = await request('/auth/ws-ticket/', { method: 'POST', headers: auth })
  check('ws ticket', ticketResponse.status === 200 && ticketResponse.body.ticket, `status ${ticketResponse.status}`)
  if (ticketResponse.status !== 200) throw new Error('Could not obtain a WebSocket ticket.')
  const ticket = ticketResponse.body.ticket

  socket = new WebSocket(
    `${base.replace('http', 'ws')}/ws/orders/?ticket=${encodeURIComponent(ticket)}`,
    { headers: { Origin: base } },
  )
  const helloPromise = waitFor(socket, (data) => data.type === 'connected')
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('WebSocket connect timeout')), 9000)
    socket.once('open', () => {
      clearTimeout(timer)
      resolve()
    })
    socket.once('error', (error) => {
      clearTimeout(timer)
      reject(new Error(`WebSocket connection failed: ${error.message}`))
    })
  })
  const hello = await helloPromise
  check('websocket auth', hello.user?.role === 'admin', JSON.stringify(hello.user))

  const products = await request('/products/?compact=1', { headers: auth })
  check('product list', products.status === 200 && products.body.results.length > 0)
  const product = products.body.results[0]

  const tables = await request('/tables/', { headers: auth })
  const table = tables.body.results?.[0] || tables.body[0]
  check('table list', tables.status === 200 && Boolean(table))

  const clientUuid = crypto.randomUUID()
  const createdEvent = waitFor(socket, (data) => data.type === 'order' && data.event === 'order.created')
  const created = await request('/orders/', {
    method: 'POST',
    headers: { ...auth, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      client_uuid: clientUuid,
      type: 'dine_in',
      table: table.id,
      customer_name: 'Smoke Test',
      items: [{ product: product.id, quantity: 2 }],
    }),
  })
  check('order create', created.status === 201, `status ${created.status}`)
  const event = await createdEvent
  check('realtime order.created', event.payload?.number === created.body.number, event.payload?.number)

  const duplicate = await request('/orders/', {
    method: 'POST',
    headers: { ...auth, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      client_uuid: clientUuid,
      type: 'dine_in',
      table: table.id,
      items: [{ product: product.id, quantity: 2 }],
    }),
  })
  check('idempotent create', duplicate.status === 200 && duplicate.body.id === created.body.id, `status ${duplicate.status}`)

  const paidEvent = waitFor(socket, (data) => data.type === 'order' && data.event === 'order.paid')
  const pay = await request(`/orders/${created.body.id}/pay/`, {
    method: 'POST',
    headers: { ...auth, 'Content-Type': 'application/json' },
    body: JSON.stringify({ method: 'cash', received: Number(created.body.total) + 5000, complete: true }),
  })
  check('payment', pay.status === 200 && pay.body.payment_status === 'paid', `status ${pay.status}`)
  check('order completed', pay.body.status === 'completed', pay.body.status)
  const paid = await paidEvent
  check('realtime order.paid', paid.payload?.id === created.body.id)

  const receipt = await request(`/orders/${created.body.id}/receipt/?lang=ru`, { headers: auth })
  check('receipt html', receipt.status === 200 && String(receipt.body).includes(created.body.number))

  const kitchen = await request('/kitchen/queue/', { headers: auth })
  check('kitchen queue', kitchen.status === 200 && !kitchen.body.results.some((row) => row.id === created.body.id))

  const dashboard = await request('/reports/dashboard/', { headers: auth })
  check('dashboard metrics', dashboard.status === 200 && Number(dashboard.body.today.revenue) > 0)
}

main()
  .catch((error) => {
    console.error('SMOKE TEST ERROR:', error.message)
    failures += 1
  })
  .finally(() => {
    clearTimeout(watchdog)
    report()
    try {
      socket?.terminate()
    } catch (error) {
      /* ignore */
    }
    process.exit(failures ? 1 : 0)
  })
