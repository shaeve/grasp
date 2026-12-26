// Mask an API key for display: a dot leader plus the last four characters.
// Empty/absent keys render as nothing (the field shows a placeholder instead).
export function maskKey(key) {
  if (!key) return ''
  return '…' + key.slice(-4)
}
