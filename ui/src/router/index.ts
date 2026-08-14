import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/realtime' },
    { path: '/realtime', component: () => import('../views/Realtime.vue') },
    { path: '/file', component: () => import('../views/FileTranscribe.vue') },
    { path: '/settings', component: () => import('../views/Settings.vue') },
  ],
})

export default router
