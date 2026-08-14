<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { RealtimeWsClient } from '../services/ws'
import { MicrophoneStreamer } from '../utils/audio'
import { formatDuration, downloadText } from '../utils/format'
import { TranscriptBuffer } from '../utils/transcript'
import type { TranscriptionRequest } from '../types/transcription'

const running = ref(false)
const connecting = ref(false)
const transcript = ref('')
const errorMessage = ref('')
const elapsedSeconds = ref(0)
const sampleRate = ref(16000)
const chunkSize = ref('5,10,5')
const form = ref<TranscriptionRequest>({
  mode: '2pass',
  chunk_size: [5, 10, 5],
  chunk_interval: 10,
  encoder_chunk_look_back: 4,
  decoder_chunk_look_back: 0,
  use_itn: true,
  hotwords: '',
})

const timerLabel = computed(() => formatDuration(elapsedSeconds.value))
const wordCount = computed(() => transcript.value.replace(/\s/g, '').length)
const waveform = [34, 60, 80, 48, 94, 70, 38, 62, 86, 50, 76, 42, 65, 88, 54, 72, 36, 58, 82, 46, 68, 90, 56, 40, 74, 52, 84, 64]
const buffer = new TranscriptBuffer()
let ws: RealtimeWsClient | undefined
let microphone: MicrophoneStreamer | undefined
let timer: number | undefined

function buildRequest(): TranscriptionRequest {
  const values = chunkSize.value.split(',').map((item) => Number(item.trim()))
  if (values.length !== 3 || values.some((item) => !Number.isInteger(item) || item <= 0)) {
    throw new Error('分块参数需要是三个正整数，例如 5,10,5')
  }
  return { ...form.value, chunk_size: values }
}

async function startRecording(): Promise<void> {
  connecting.value = true
  errorMessage.value = ''
  try {
    ws = new RealtimeWsClient()
    ws.onMessage((message) => {
      if (!message.success) {
        errorMessage.value = message.message
        return
      }
      if (message.text) transcript.value = buffer.append(message)
    })
    await ws.connect(buildRequest())
    microphone = new MicrophoneStreamer({ sampleRate: sampleRate.value, frameMs: 20 })
    await microphone.start((pcm) => ws?.sendAudio(pcm))
    running.value = true
    elapsedSeconds.value = 0
    timer = window.setInterval(() => { elapsedSeconds.value += 1 }, 1000)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '无法启动录音'
    await stopRecording()
  } finally {
    connecting.value = false
  }
}

async function stopRecording(): Promise<void> {
  if (timer !== undefined) window.clearInterval(timer)
  timer = undefined
  await microphone?.stop()
  ws?.close()
  microphone = undefined
  ws = undefined
  running.value = false
}

function clearTranscript(): void {
  buffer.reset()
  transcript.value = ''
  errorMessage.value = ''
}

async function copyTranscript(): Promise<void> {
  if (!transcript.value) return
  await navigator.clipboard.writeText(transcript.value)
}

function exportTranscript(): void {
  if (transcript.value) downloadText(`funasr-${new Date().toISOString().slice(0, 10)}.txt`, transcript.value)
}

onBeforeUnmount(stopRecording)
</script>

<template>
  <section class="page realtime-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">实时工作台</p>
        <h1>实时转录</h1>
      </div>
      <div class="session-state" :class="{ active: running, waiting: connecting }">
        <span class="status-dot" aria-hidden="true"></span>
        {{ running ? '正在收音' : connecting ? '正在连接' : '准备就绪' }}
      </div>
    </header>

    <div class="realtime-grid">
      <section class="app-panel capture-panel">
        <div class="panel-heading">
          <div>
            <p class="panel-kicker">麦克风输入</p>
            <h2>{{ timerLabel }}</h2>
          </div>
          <span class="audio-format">{{ sampleRate / 1000 }} kHz PCM</span>
        </div>

        <div class="waveform" :class="{ active: running }" aria-hidden="true">
          <span v-for="(height, index) in waveform" :key="index" class="wave-bar" :style="{ '--bar-height': `${height}%`, '--bar-delay': `${index * 55}ms` }"></span>
        </div>

        <div class="recording-control">
          <button
            class="record-button"
            :class="{ active: running, loading: connecting }"
            type="button"
            :title="running ? '停止录音' : '开始录音'"
            :aria-label="running ? '停止录音' : '开始录音'"
            :disabled="connecting"
            @click="running ? stopRecording() : startRecording()"
          >
            <span aria-hidden="true"></span>
          </button>
          <span>{{ running ? '点击停止' : '点击开始' }}</span>
        </div>
        <p v-if="errorMessage" class="inline-error">{{ errorMessage }}</p>
      </section>

      <section class="app-panel transcript-panel">
        <div class="panel-heading transcript-heading">
          <div>
            <p class="panel-kicker">转录结果</p>
            <h2>{{ wordCount }} 字</h2>
          </div>
          <div class="panel-actions">
            <button class="text-button" type="button" :disabled="!transcript" @click="copyTranscript">复制</button>
            <button class="text-button" type="button" :disabled="!transcript" @click="exportTranscript">导出</button>
            <button class="text-button danger" type="button" :disabled="!transcript" @click="clearTranscript">清空</button>
          </div>
        </div>
        <div class="transcript-body" :class="{ empty: !transcript }">
          <p v-if="transcript">{{ transcript }}</p>
          <span v-else>等待语音输入</span>
        </div>
      </section>
    </div>

    <section class="settings-strip" aria-label="实时识别设置">
      <label class="field">
        <span>识别模式</span>
        <select v-model="form.mode">
          <option value="2pass">双阶段识别</option>
          <option value="online">实时识别</option>
          <option value="offline">离线识别</option>
        </select>
      </label>
      <label class="field">
        <span>分块参数</span>
        <input v-model="chunkSize" inputmode="numeric" />
      </label>
      <label class="field compact-field">
        <span>发送间隔</span>
        <input v-model.number="form.chunk_interval" type="number" min="1" step="1" />
      </label>
      <label class="field hotword-field">
        <span>热词</span>
        <input v-model="form.hotwords" placeholder="可选" />
      </label>
      <label class="toggle-field">
        <input v-model="form.use_itn" type="checkbox" />
        <span aria-hidden="true"></span>
        <strong>文本规整</strong>
      </label>
    </section>
  </section>
</template>
