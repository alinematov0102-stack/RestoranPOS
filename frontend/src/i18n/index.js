import { createI18n } from 'vue-i18n'
import uz from './uz'
import ru from './ru'
import en from './en'

const saved = localStorage.getItem('r3d.lang')
const locale = ['uz', 'ru', 'en'].includes(saved) ? saved : 'uz'

const i18n = createI18n({
  legacy: false,
  globalInjection: true,
  locale,
  fallbackLocale: 'uz',
  messages: { uz, ru, en },
  missingWarn: false,
  fallbackWarn: false,
})

export default i18n
