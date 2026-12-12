import axios from 'axios'
/** Only for idempotent preview rendering; never use for persistent writes. */
export async function previewWhenAvailable(load: () => Promise<Blob>, signal: AbortSignal) {
  for (let busy = 0; ; busy++) {
    if (signal.aborted) throw new Error('Preview cancelled')
    try { return await load() }
    catch (error) {
      if (!axios.isAxiosError(error) || error.response?.status !== 429 || busy >= 3 || signal.aborted) throw error
      await new Promise<void>((resolve, reject) => {
        const aborted = () => { clearTimeout(timer); reject(new Error('Preview cancelled')) }
        const timer = setTimeout(() => { signal.removeEventListener('abort', aborted); resolve() }, 200 * 2 ** busy)
        signal.addEventListener('abort', aborted, { once: true })
        if (signal.aborted) { signal.removeEventListener('abort', aborted); aborted() }
      })
    }
  }
}
