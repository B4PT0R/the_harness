// Acquiring storage can itself throw SecurityError (not only getItem/setItem).
export function getSessionStorage() {
  try { return globalThis.sessionStorage; } catch { return undefined; }
}
