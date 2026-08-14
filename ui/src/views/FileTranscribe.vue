<script setup lang="ts">
import { computed, ref } from 'vue'
import { uploadFileTranscribe, uploadFileTranscribeStream } from '../services/api'
import { downloadText } from '../utils/format'
import type { FileTranscriptionRequest, TranscriptionEvent, TranscriptionMode } from '../types/transcription'

const fileInput = ref<HTMLInputElement>()
const file = ref<File>()
const dragActive = ref(false)
const processing = ref(false)
const streamResults = ref(true)
const output = ref('')
const errorMessage = ref('')
const progress = ref(0)
const mode = ref<TranscriptionMode>('offline')
const chunkSize = ref('5,10,5')
const hotwords = ref('')
const useItn = ref(true)
const sampleRate = ref(16000)

const supported = ['audio/wav', 'audio/mpeg', 'audio/flac', 'audio/x-m4a', 'audio/mp4']
const fileSize = computed(() => file.value ? formatBytes(file.value.size) : '')
const outputCount = computed(() => output.value.replace(/\s/g, '').length)

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function pickFile(): void {
  fileInput.value?.click()
}

function acceptFile(candidate?: File): void {
  if (!candidate) return
  const allowedExtension = /\.(wav|pcm|mp3|flac|m4a)$/i.test(candidate.name)
  if (!allowedExtension && !supported.includes(candidate.type)) {
    errorMessage.value = '请选择 WAV、PCM、MP3、FLAC 或 M4A 音频文件'
    return
  }
  file.value = candidate
  errorMessage.value = ''
  output.value = ''
  progress.value = 0
}

function onInput(event: Event): void {
  acceptFile((event.target as HTMLInputElement).files?.[0])
}

function onDrop(event: DragEvent): void {
  dragActive.value = false
  acceptFile(event.dataTransfer?.files[0])
}

function requestOptions(): FileTranscriptionRequest {
  const values = chunkSize.value.split(',').map((item) => Number(item.trim()))
  if (values.length !== 3 || values.some((item) => !Number.isInteger(item) || item <= 0)) {
    throw new Error('分块参数需要是三个正整数，例如 5,10,5')
  }
  return {
    mode: mode.value,
    chunk_size: values,
    chunk_interval: 10,
    encoder_chunk_look_back: 4,
    decoder_chunk_look_back: 0,
    use_itn: useItn.value,
    hotwords: hotwords.value,
    audio_fs: sampleRate.value,
  }
}

function handleEvent(event: TranscriptionEvent): void {
  if (event.type === 'progress') progress.value = event.progress_percent || 0
  if (event.type === 'transcription' && event.text) output.value = event.text
  if (event.type === 'complete') {
    output.value = event.final_text || output.value
    progress.value = 100
  }
  if (event.type === 'error') errorMessage.value = event.message || '转录失败'
}

async function transcribe(): Promise<void> {
  if (!file.value || processing.value) return
  processing.value = true
  output.value = ''
  errorMessage.value = ''
  progress.value = 0
  try {
    const options = requestOptions()
    if (streamResults.value) {
      await uploadFileTranscribeStream(file.value, options, handleEvent)
    } else {
      const response = await uploadFileTranscribe(file.value, options)
      if (!response.success) throw new Error(response.message)
      output.value = response.text || ''
      progress.value = 100
    }
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '转录失败'
  } finally {
    processing.value = false
  }
}

function clear(): void {
  file.value = undefined
  output.value = ''
  errorMessage.value = ''
  progress.value = 0
  if (fileInput.value) fileInput.value.value = ''
}

function exportTranscript(): void {
  if (output.value) downloadText(`${file.value?.name || 'funasr'}-transcript.txt`, output.value)
}
</script>

<template>
  <section class="page file-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">音频工作台</p>
        <h1>文件转录</h1>
      </div>
      <span class="format-note">WAV · PCM · MP3 · FLAC · M4A</span>
    </header>

    <div class="file-grid">
      <section class="app-panel upload-panel">
        <div class="panel-heading">
          <div>
            <p class="panel-kicker">选择音频</p>
            <h2>{{ file ? file.name : '本地文件' }}</h2>
          </div>
          <button class="text-button" type="button" @click="pickFile">浏览</button>
        </div>
        <input ref="fileInput" class="visually-hidden" type="file" accept=".wav,.pcm,.mp3,.flac,.m4a" @change="onInput" />
        <div
          class="drop-zone"
          :class="{ active: dragActive, selected: file }"
          tabindex="0"
          role="button"
          @click="pickFile"
          @dragenter.prevent="dragActive = true"
          @dragover.prevent="dragActive = true"
          @dragleave.prevent="dragActive = false"
          @drop.prevent="onDrop"
          @keydown.enter="pickFile"
        >
          <template v-if="file">
            <strong>{{ file.name }}</strong>
            <span>{{ fileSize }}</span>
          </template>
          <template v-else>
            <strong>拖入音频文件</strong>
            <span>或点击浏览</span>
          </template>
        </div>
        <p v-if="errorMessage" class="inline-error">{{ errorMessage }}</p>

        <div class="upload-controls">
          <label class="field">
            <span>识别模式</span>
            <select v-model="mode">
              <option value="offline">离线识别</option>
              <option value="2pass">双阶段识别</option>
              <option value="online">实时识别</option>
            </select>
          </label>
          <label class="field">
            <span>分块参数</span>
            <input v-model="chunkSize" inputmode="numeric" />
          </label>
          <label class="field">
            <span>热词</span>
            <input v-model="hotwords" placeholder="可选" />
          </label>
          <label class="toggle-field">
            <input v-model="streamResults" type="checkbox" />
            <span aria-hidden="true"></span>
            <strong>流式显示</strong>
          </label>
          <label class="toggle-field">
            <input v-model="useItn" type="checkbox" />
            <span aria-hidden="true"></span>
            <strong>文本规整</strong>
          </label>
        </div>
        <div class="upload-footer">
          <button class="primary-button" type="button" :disabled="!file || processing" @click="transcribe">
            {{ processing ? '转录中' : '开始转录' }}
          </button>
          <button class="text-button danger" type="button" :disabled="processing" @click="clear">清空</button>
          <span v-if="processing" class="progress-label">{{ Math.round(progress) }}%</span>
        </div>
        <div v-if="processing" class="progress-track" aria-label="转录进度"><span :style="{ width: `${progress}%` }"></span></div>
      </section>

      <section class="app-panel file-result-panel">
        <div class="panel-heading transcript-heading">
          <div>
            <p class="panel-kicker">转录结果</p>
            <h2>{{ outputCount }} 字</h2>
          </div>
          <button class="text-button" type="button" :disabled="!output" @click="exportTranscript">导出</button>
        </div>
        <div class="transcript-body" :class="{ empty: !output }">
          <p v-if="output">{{ output }}</p>
          <span v-else>{{ processing ? '正在识别音频' : '等待文件转录' }}</span>
        </div>
      </section>
    </div>
  </section>
</template>
