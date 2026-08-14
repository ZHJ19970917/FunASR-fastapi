import type { TranscriptionResponse } from '../types/transcription'

export class TranscriptBuffer {
  private finalText = ''
  private onlineText = ''

  append(message: TranscriptionResponse): string {
    const text = message.text || ''
    if (message.mode === '2pass-online') {
      this.onlineText += text
    } else if (message.mode === 'online') {
      this.finalText += text
    } else {
      this.finalText += text
      this.onlineText = ''
    }
    return this.text
  }

  reset(): void {
    this.finalText = ''
    this.onlineText = ''
  }

  get text(): string {
    return this.finalText + this.onlineText
  }
}
