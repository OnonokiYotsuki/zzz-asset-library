async function request(method, url, body) {
  const opts = { method, headers: {} }
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  const r = await fetch(url, opts)
  if (!r.ok) {
    let msg = `${r.status}`
    try {
      const j = await r.json()
      msg = j.detail || msg
    } catch {}
    throw new Error(msg)
  }
  const ct = r.headers.get('content-type') || ''
  return ct.includes('json') ? r.json() : r
}

export const api = {
  get: (url, params) => {
    if (params) {
      const sp = new URLSearchParams()
      for (const [k, v] of Object.entries(params)) {
        if (v !== '' && v !== null && v !== undefined && v !== false) sp.set(k, v)
      }
      const qs = sp.toString()
      if (qs) url += '?' + qs
    }
    return request('GET', url)
  },
  post: (url, body = {}) => request('POST', url, body),
  put: (url, body) => request('PUT', url, body),
  patch: (url, body) => request('PATCH', url, body),
  del: (url) => request('DELETE', url),
}

export function formatSize(n) {
  if (n == null) return ''
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB'
  return (n / 1024 / 1024).toFixed(1) + ' MB'
}

export function formatDuration(sec) {
  if (sec == null) return '--:--'
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return `${m}:${String(s).padStart(2, '0')}`
}

export async function downloadZip(ids) {
  const r = await fetch('/api/export/zip', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ids }),
  })
  if (!r.ok) {
    let msg = r.status
    try { msg = (await r.json()).detail } catch {}
    throw new Error(msg)
  }
  const failed = Number(r.headers.get('X-Export-Failed') || 0)
  const blob = await r.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = 'zzz_assets.zip'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 10000)
  return failed
}
