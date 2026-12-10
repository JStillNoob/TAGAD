import { readonly, ref } from 'vue'

const fatalErrorState = ref(null)

export const fatalError = readonly(fatalErrorState)

export function captureFatalError(error, info = '') {
  if (typeof console !== 'undefined' && typeof console.error === 'function') {
    console.error('[TAGAD UI Error]', info || 'unhandled', error)
  }
  fatalErrorState.value = {
    message: 'An unexpected display error interrupted this page. Your saved records and sessions are unaffected.',
    context: typeof info === 'string' ? info : '',
    timestamp: Date.now(),
  }
}

export function clearFatalError() {
  fatalErrorState.value = null
}
