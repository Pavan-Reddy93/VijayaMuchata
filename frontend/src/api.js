const API_BASE = '/api'

export async function humanizeText(text, tone, strength, modelName) {
  const response = await fetch(`${API_BASE}/humanize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, tone, strength, model_name: modelName }),
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.detail || `Request failed (${response.status})`)
  }

  return response.json()
}

export async function humanizeMultiPass(text, tone, strength, passes, modelName) {
  const response = await fetch(`${API_BASE}/humanize/multi`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, tone, strength, passes, model_name: modelName }),
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.detail || `Multi-pass request failed (${response.status})`)
  }

  return response.json()
}

export async function humanizeChunked(text, tone, strength, passes, modelName, onProgress) {
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), 600000) // 10 min global timeout

  let response
  try {
    response = await fetch(`${API_BASE}/humanize/chunked`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, tone, strength, passes, model_name: modelName }),
      signal: controller.signal,
    })
  } catch (err) {
    clearTimeout(timeoutId)
    if (err.name === 'AbortError') {
      const modelHint = modelName ? ` using ${modelName}` : ''
      throw new Error(
        `Request timed out after 10 minutes${modelHint}. ` +
        `Try a smaller document or switch to gemma2:2b for faster processing.`
      )
    }
    throw new Error('Cannot connect to backend. Is the server running?')
  }

  clearTimeout(timeoutId)

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.detail || `Chunked request failed (${response.status})`)
  }

  if (!response.body) {
    throw new Error('Streaming not supported by this browser')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    let result
    try {
      result = await reader.read()
    } catch {
      throw new Error('Connection lost during processing. Check backend logs.')
    }

    const { done, value } = result
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        try {
          const data = JSON.parse(line.slice(6))
          if (data.type === 'progress' && onProgress) {
            onProgress(data.chunk, data.total)
          } else if (data.type === 'error') {
            throw new Error(data.detail || 'Chunk processing failed')
          } else if (data.type === 'complete') {
            return data
          }
        } catch (parseErr) {
          if (parseErr instanceof SyntaxError) continue
          throw parseErr
        }
      }
    }
  }

  throw new Error('Stream ended without completion event')
}

export async function warmupModel(modelName) {
  const response = await fetch(`${API_BASE}/warmup`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model_name: modelName || undefined }),
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.detail || `Warmup failed (${response.status})`)
  }

  return response.json()
}

export async function uploadFile(file) {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${API_BASE}/upload`, {
    method: 'POST',
    body: formData,
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.detail || `Upload failed (${response.status})`)
  }

  return response.json()
}

export async function exportPdf(text, title = 'Humanized Text', meta = {}) {
  const response = await fetch(`${API_BASE}/export/pdf`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, title, ...meta }),
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.detail || `PDF export failed (${response.status})`)
  }

  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'vijayamuchata-output.pdf'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}
