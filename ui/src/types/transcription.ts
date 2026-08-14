export type TranscriptionMode = 'online' | 'offline' | '2pass'
export type ConnectionState = 'idle' | 'connecting' | 'recording' | 'processing' | 'error'

export interface TranscriptionRequest {
  mode: TranscriptionMode
  chunk_size: number[]
  chunk_interval: number
  encoder_chunk_look_back: number
  decoder_chunk_look_back: number
  use_itn: boolean
  hotwords: string
}

export interface FileTranscriptionRequest extends TranscriptionRequest {
  audio_fs: number
}

export interface TranscriptionResponse {
  success: boolean
  message: string
  text?: string
  timestamp?: string
  wav_name?: string
  mode?: string
  is_final?: boolean
}

export interface TranscriptionEvent {
  success: boolean
  type: 'start' | 'progress' | 'transcription' | 'complete' | 'error'
  message?: string
  text?: string
  timestamp?: string
  wav_name?: string
  mode?: string
  is_final?: boolean
  current_chunk?: number
  total_chunks?: number
  progress_percent?: number
  final_text?: string
  final_timestamp?: string
}

export interface ConfigResponse {
  asr_host: string
  asr_port: number
  use_ssl?: boolean
  supported_formats: string[]
  modes: TranscriptionMode[]
  default_sample_rate: number
}

export interface HealthResponse {
  status: string
  service: string
}
