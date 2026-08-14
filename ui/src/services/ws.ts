import type { TranscriptionRequest, TranscriptionResponse } from '../types/transcription'

type MessageHandler = (message: TranscriptionResponse) => void

export class RealtimeWsClient {
  private socket?: WebSocket
  private messageHandler?: MessageHandler
  private readonly url: string

  constructor(clientId = crypto.randomUUID?.() || Math.random().toString(36).slice(2)) {
    const origin = (import.meta.env.VITE_WS_ORIGIN || window.location.origin.replace(/^http/, 'ws')).replace(/\/$/, '')
    this.url = `${origin}/ws/transcribe/${clientId}`
  }

  connect(config: TranscriptionRequest): Promise<void> {
    if (this.socket?.readyState === WebSocket.OPEN) return Promise.resolve()
    this.socket = new WebSocket(this.url, 'binary')
    return new Promise((resolve, reject) => {
      if (!this.socket) return
      this.socket.onopen = () => {
        this.socket?.send(JSON.stringify(config))
        resolve()
      }
      this.socket.onerror = () => reject(new Error('无法连接转录服务'))
      this.socket.onmessage = (event) => {
        try {
          this.messageHandler?.(JSON.parse(event.data) as TranscriptionResponse)
        } catch {
          // Ignore malformed upstream payloads without disconnecting the microphone.
        }
      }
    })
  }

  onMessage(handler: MessageHandler): void {
    this.messageHandler = handler
  }

  sendAudio(buffer: ArrayBufferLike): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(buffer)
  }

  close(): void {
    this.socket?.close()
    this.socket = undefined
  }
}
