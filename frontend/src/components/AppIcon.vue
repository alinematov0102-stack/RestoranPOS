<script setup>
const props = defineProps({
  name: { type: String, required: true },
  size: { type: [Number, String], default: 20 },
})
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    class="icon"
  >
    <template v-if="props.name === 'dashboard'">
      <rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" />
      <rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" />
    </template>
    <template v-else-if="props.name === 'pos'">
      <circle cx="9" cy="20" r="1.4" /><circle cx="18" cy="20" r="1.4" />
      <path d="M2 3h3l2.4 11.2a2 2 0 0 0 2 1.6h8.2a2 2 0 0 0 2-1.6L21 7H6" />
    </template>
    <template v-else-if="props.name === 'orders'">
      <path d="M6 2h12a1 1 0 0 1 1 1v18l-3-2-2 2-2-2-2 2-2-2-3 2V3a1 1 0 0 1 1-1z" /><path d="M9 7h6M9 11h6M9 15h4" />
    </template>
    <template v-else-if="props.name === 'kitchen'">
      <path d="M12 22c4 0 6-2.6 6-6 0-2.5-1.6-4.5-3.2-6.2C13.2 8 12 6 12 3c-2 2.2-3 4.2-3 6.2 0 1.1.4 2 .9 2.8-.9-.2-1.6-.7-2.1-1.4C6.6 12 6 13.7 6 16c0 3.4 2 6 6 6z" />
    </template>
    <template v-else-if="props.name === 'products'">
      <path d="M21 8.5 12 3 3 8.5v7L12 21l9-5.5v-7z" /><path d="M3 8.5 12 14l9-5.5M12 14v7" />
    </template>
    <template v-else-if="props.name === 'categories'">
      <path d="M12 3 3 8l9 5 9-5-9-5z" /><path d="m3 13 9 5 9-5M3 18l9 5 9-5" />
    </template>
    <template v-else-if="props.name === 'tables'">
      <rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" />
    </template>
    <template v-else-if="props.name === 'staff'">
      <circle cx="9" cy="8" r="3.4" /><path d="M2.5 21c0-3.3 2.9-5.6 6.5-5.6s6.5 2.3 6.5 5.6" />
      <path d="M17 5.2a3.2 3.2 0 0 1 0 6.2M18.5 17.2c2 .6 3.3 1.9 3.3 3.8" />
    </template>
    <template v-else-if="props.name === 'customers'">
      <circle cx="12" cy="8" r="3.6" /><path d="M4.5 21c0-3.6 3.4-6.2 7.5-6.2s7.5 2.6 7.5 6.2" />
    </template>
    <template v-else-if="props.name === 'reservations'">
      <rect x="3" y="5" width="18" height="16" rx="2" /><path d="M16 3v4M8 3v4M3 10h18" />
      <path d="M8 14h3M8 17h6" />
    </template>
    <template v-else-if="props.name === 'inventory'">
      <path d="M3 8.5 12 3l9 5.5V20a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8.5z" /><path d="M3 8.5 12 14l9-5.5M8 5l9 5.5V17" />
    </template>
    <template v-else-if="props.name === 'finance'">
      <rect x="3" y="6" width="18" height="13" rx="2.5" /><path d="M3 10h18M16 15h2" /><path d="M6 6V5a1 1 0 0 1 1-1h8" />
    </template>
    <template v-else-if="props.name === 'reports'">
      <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />
    </template>
    <template v-else-if="props.name === 'backup'">
      <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" /><path d="M17 21v-7H7v7M7 3v4h7" />
    </template>
    <template v-else-if="props.name === 'settings'">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
    </template>
    <template v-else-if="props.name === 'help'">
      <circle cx="12" cy="12" r="9" /><path d="M9.2 9a2.9 2.9 0 1 1 4.3 2.6c-.9.5-1.5 1.2-1.5 2.2v.4" /><circle cx="12" cy="17.5" r=".9" />
    </template>
    <template v-else-if="props.name === 'building'">
      <path d="M4 21V4a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v17M15 9h4a1 1 0 0 1 1 1v11M8 7h3M8 11h3M8 15h3M2 21h20" />
    </template>
    <template v-else-if="props.name === 'audit'">
      <circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" />
    </template>
    <template v-else-if="props.name === 'logout'">
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5M21 12H9" />
    </template>
    <template v-else-if="props.name === 'sun'">
      <circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </template>
    <template v-else-if="props.name === 'moon'">
      <path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </template>
    <template v-else-if="props.name === 'bell'">
      <path d="M18 8a6 6 0 1 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10.3 21a2 2 0 0 0 3.4 0" />
    </template>
    <template v-else-if="props.name === 'plus'">
      <path d="M12 5v14M5 12h14" />
    </template>
    <template v-else-if="props.name === 'search'">
      <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
    </template>
    <template v-else-if="props.name === 'close'">
      <path d="M6 6l12 12M18 6 6 18" />
    </template>
    <template v-else-if="props.name === 'menu'">
      <path d="M3 6h18M3 12h18M3 18h18" />
    </template>
    <template v-else-if="props.name === 'print'">
      <path d="M6 9V3h12v6M6 18H4a1 1 0 0 1-1-1v-5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v5a1 1 0 0 1-1 1h-2" />
      <rect x="6" y="14" width="12" height="7" rx="1" />
    </template>
    <template v-else-if="props.name === 'download'">
      <path d="M12 3v12M7 11l5 5 5-5M4 21h16" />
    </template>
    <template v-else-if="props.name === 'check'">
      <path d="m4 12 5 5L20 6" />
    </template>
    <template v-else-if="props.name === 'edit'">
      <path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4L16.5 3.5z" />
    </template>
    <template v-else-if="props.name === 'trash'">
      <path d="M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15" />
    </template>
    <template v-else-if="props.name === 'refresh'">
      <path d="M21 12a9 9 0 1 1-2.6-6.4M21 3v6h-6" />
    </template>
    <template v-else-if="props.name === 'wifi-off'">
      <path d="M2 2l20 20M8.5 16.5a5 5 0 0 1 7 0M5 12.9a10 10 0 0 1 3.5-2.3M2 8.8a15 15 0 0 1 4.2-2.5M22 8.8a15 15 0 0 0-9.5-2.7M19 12.9a10 10 0 0 0-2.5-1.8" />
      <circle cx="12" cy="20" r="1" />
    </template>
    <template v-else-if="props.name === 'arrow-right'">
      <path d="M5 12h14M13 6l6 6-6 6" />
    </template>
    <template v-else-if="props.name === 'table'">
      <rect x="3" y="4" width="18" height="4" rx="2" /><path d="M6 8v12M18 8v12M4 14h16" />
    </template>
    <template v-else-if="props.name === 'cart'">
      <circle cx="9" cy="20" r="1.4" /><circle cx="18" cy="20" r="1.4" />
      <path d="M2 3h3l2.4 11.2a2 2 0 0 0 2 1.6h8.2a2 2 0 0 0 2-1.6L21 7H6" />
    </template>
    <template v-else-if="props.name === 'eye'">
      <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" />
      <circle cx="12" cy="12" r="2.8" />
    </template>
    <template v-else-if="props.name === 'eye-off'">
      <path d="M2 2l20 20" />
      <path d="M10 5.8A10.4 10.4 0 0 1 12 5.5c6.4 0 10 6.5 10 6.5a18 18 0 0 1-3.2 4M6.2 7.9A17.6 17.6 0 0 0 2 12s3.6 6.5 10 6.5a10 10 0 0 0 4.2-.9" />
      <path d="M9.9 9.9a2.9 2.9 0 0 0 4.1 4.1" />
    </template>
    <template v-else>
      <circle cx="12" cy="12" r="9" />
    </template>
  </svg>
</template>
