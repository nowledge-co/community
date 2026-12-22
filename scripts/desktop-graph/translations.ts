import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import resources from 'graph-translations'

i18n.use(initReactI18next).init({
  lng: navigator.language, fallbackLng: 'en', resources, initImmediate: false,
  interpolation: { escapeValue: false },
})
export default i18n
export const getDateLocale = () => i18n.resolvedLanguage ?? 'en'
