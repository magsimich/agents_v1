import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // /api -> api.py (python api.py, порт 8000): карточки идей и свайпы
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        // прокси подменяет Host; настоящий адрес страницы передаём отдельно (api.py сверяет его с Origin)
        configure: proxy => proxy.on('proxyReq', (proxyReq, req) => {
          if (req.headers.host) proxyReq.setHeader('X-Forwarded-Host', req.headers.host)
        }),
      },
    },
  },
})
