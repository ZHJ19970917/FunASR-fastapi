<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getConfig, getHealth, updateConfig } from '../services/api'

const loading = ref(true)
const saving = ref(false)
const serviceState = ref<'ready' | 'offline' | 'checking'>('checking')
const message = ref('')
const host = ref('localhost')
const port = ref(10095)
const chunkSize = ref('5,10,5')
const useSsl = ref(false)
const sampleRate = ref(16000)

async function load(): Promise<void> {
  loading.value = true
  message.value = ''
  serviceState.value = 'checking'
  try {
    const [config, health] = await Promise.all([getConfig(), getHealth()])
    host.value = config.asr_host
    port.value = config.asr_port
    useSsl.value = Boolean(config.use_ssl)
    sampleRate.value = config.default_sample_rate
    serviceState.value = health.status === 'healthy' ? 'ready' : 'offline'
  } catch {
    serviceState.value = 'offline'
    message.value = '无法读取服务设置'
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  saving.value = true
  message.value = ''
  try {
    await updateConfig({ host: host.value, port: port.value, chunk_size: chunkSize.value, use_ssl: useSsl.value })
    message.value = '服务设置已更新'
    await load()
  } catch (error) {
    message.value = error instanceof Error ? error.message : '保存失败'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="page settings-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">服务管理</p>
        <h1>服务设置</h1>
      </div>
      <div class="session-state" :class="{ active: serviceState === 'ready', waiting: serviceState === 'checking' }">
        <span class="status-dot" aria-hidden="true"></span>
        {{ serviceState === 'ready' ? '服务正常' : serviceState === 'checking' ? '检查服务中' : '服务不可用' }}
      </div>
    </header>

    <section class="app-panel settings-panel">
      <div class="panel-heading">
        <div>
          <p class="panel-kicker">FunASR 上游服务</p>
          <h2>{{ loading ? '读取设置中' : '连接配置' }}</h2>
        </div>
        <button class="text-button" type="button" :disabled="loading" @click="load">刷新</button>
      </div>
      <div class="settings-form">
        <label class="field">
          <span>服务地址</span>
          <input v-model="host" autocomplete="off" />
        </label>
        <label class="field compact-field">
          <span>端口</span>
          <input v-model.number="port" type="number" min="1" max="65535" />
        </label>
        <label class="field">
          <span>默认分块</span>
          <input v-model="chunkSize" inputmode="numeric" />
        </label>
        <div class="service-fact">
          <span>默认采样率</span>
          <strong>{{ sampleRate / 1000 }} kHz</strong>
        </div>
        <label class="toggle-field ssl-toggle">
          <input v-model="useSsl" type="checkbox" />
          <span aria-hidden="true"></span>
          <strong>安全连接</strong>
        </label>
      </div>
      <div class="settings-footer">
        <button class="primary-button" type="button" :disabled="loading || saving" @click="save">{{ saving ? '保存中' : '保存设置' }}</button>
        <span v-if="message" :class="{ 'inline-error': serviceState === 'offline' }" class="settings-message">{{ message }}</span>
      </div>
    </section>
  </section>
</template>
