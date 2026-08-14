import type { ConfigResponse, FileTranscriptionRequest, HealthResponse, TranscriptionEvent, TranscriptionResponse } from '../types/transcription'

const apiBase = import.meta.env.VITE_API_ORIGIN || ''

async function parseError(response: Response): Promise<Error> {
  try {
    const payload = await response.json()
    return new Error(payload.detail || payload.message || `请求失败 (${response.status})`)
  } catch {
    return new Error(`请求失败 (${response.status})`)
  }
}

function buildQuery(options: FileTranscriptionRequest): URLSearchParams {
  const query = new URLSearchParams({
    mode: options.mode,
    chunk_size: options.chunk_size.join(','),
    chunk_interval: String(options.chunk_interval),
    encoder_chunk_look_back: String(options.encoder_chunk_look_back),
    decoder_chunk_look_back: String(options.decoder_chunk_look_back),
    use_itn: String(options.use_itn),
    hotwords: options.hotwords,
    audio_fs: String(options.audio_fs),
  })
  return query
}

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch(`${apiBase}/health`)
  if (!response.ok) throw await parseError(response)
  return response.json()
}

export async function getConfig(): Promise<ConfigResponse> {
  const response = await fetch(`${apiBase}/api/config`)
  if (!response.ok) throw await parseError(response)
  return response.json()
}

export async function updateConfig(payload: { host: string; port: number; chunk_size: string; use_ssl: boolean }): Promise<void> {
  const body = new URLSearchParams({
    host: payload.host,
    port: String(payload.port),
    chunk_size: payload.chunk_size,
    use_ssl: String(payload.use_ssl),
  })
  const response = await fetch(`${apiBase}/api/config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  })
  if (!response.ok) throw await parseError(response)
}

export async function uploadFileTranscribe(file: File, options: FileTranscriptionRequest): Promise<TranscriptionResponse> {
  const data = new FormData()
  data.append('file', file)
  const response = await fetch(`${apiBase}/api/transcribe/file?${buildQuery(options)}`, { method: 'POST', body: data })
  if (!response.ok) throw await parseError(response)
  return response.json()
}

export async function uploadFileTranscribeStream(
  file: File,
  options: FileTranscriptionRequest,
  onEvent: (event: TranscriptionEvent) => void,
): Promise<void> {
  const data = new FormData()
  data.append('file', file)
  const response = await fetch(`${apiBase}/api/transcribe/file/stream?${buildQuery(options)}`, { method: 'POST', body: data })
  if (!response.ok || !response.body) throw await parseError(response)

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const consume = (source: string) => {
    for (const block of source.split('\n\n')) {
      const line = block.trim().replace(/^data:\s*/, '')
      if (!line) continue
      try {
        onEvent(JSON.parse(line) as TranscriptionEvent)
      } catch {
        // Keep the stream alive when a proxy splits an SSE payload unexpectedly.
      }
    }
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lastBoundary = buffer.lastIndexOf('\n\n')
    if (lastBoundary < 0) continue
    consume(buffer.slice(0, lastBoundary + 2))
    buffer = buffer.slice(lastBoundary + 2)
  }
  buffer += decoder.decode()
  consume(buffer)
}
