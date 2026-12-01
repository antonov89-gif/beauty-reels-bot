/** Bound the lifetime of one SSE attempt; never retry a model or change session state. */
export function createEventStreamRecovery(abort: () => void, stallMs = 35_000) {
  let timer: ReturnType<typeof setTimeout> | undefined
  let disposed = false
  const clear = () => {
    if (timer !== undefined) clearTimeout(timer)
    timer = undefined
  }
  const dispose = () => {
    disposed = true
    clear()
  }
  const reconnect = () => {
    if (disposed) return
    dispose()
    abort()
  }
  const refresh = () => {
    if (disposed) return
    clear()
    timer = setTimeout(reconnect, stallMs)
  }
  return { refresh, reconnect, dispose }
}
