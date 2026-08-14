<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getHealth } from './services/api'

const serviceState = ref<'checking' | 'ready' | 'offline'>('checking')

async function checkService(): Promise<void> {
  serviceState.value = 'checking'
  try {
    await getHealth()
    serviceState.value = 'ready'
  } catch {
    serviceState.value = 'offline'
  }
}

onMounted(checkService)
</script>

<template>
  <div class="application-shell">
    <aside class="sidebar">
      <router-link class="brand" to="/realtime" aria-label="FunASR 转录工作台">
        <span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
        <span>FunASR</span>
      </router-link>

      <nav class="primary-navigation" aria-label="主导航">
        <router-link to="/realtime">实时转录</router-link>
        <router-link to="/file">文件转录</router-link>
        <router-link to="/settings">服务设置</router-link>
      </nav>

      <div class="sidebar-footer">
        <div class="service-status" :data-state="serviceState">
          <span class="status-dot" aria-hidden="true"></span>
          <span>{{ serviceState === 'ready' ? '服务已连接' : serviceState === 'offline' ? '服务不可用' : '检查服务中' }}</span>
        </div>
        <button class="text-button sidebar-action" type="button" @click="checkService">刷新状态</button>
      </div>
    </aside>

    <main class="main-content">
      <div class="mobile-brand">FunASR</div>
      <router-view />
    </main>
  </div>
</template>
