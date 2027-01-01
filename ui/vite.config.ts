import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import path from 'path'
import { readFileSync } from 'node:fs'
import { publicPages, resolveYulloPage, yulloSocialPath } from './src/yullo/config/publicSeo'
import { renderYulloPage } from './src/yullo/seo/prerender'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), {
    name: 'yullo-local-entry',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const pathname = (req.url || '/').split('?')[0]
        const hostname = (req.headers.host || '').split(':')[0]
        const yullo = /^\/yullo(?:(?:_original|2(?:\/guides)?)\/?$|\/|$)/.test(pathname) || hostname === 'yullo.co' || hostname.endsWith('.yullo.co')
        if (req.method !== 'GET' || !req.headers.accept?.includes('text/html') || !yullo || path.extname(pathname)) return next()
        try {
          // Match the separate production HTML entry during local direct navigation.
          const template = readFileSync(path.resolve(__dirname, 'src/yullo/index.html'), 'utf8')
          const page = resolveYulloPage(pathname)
          const styles = ['/src/yullo/styles/public.css']
          if (page?.key === 'home') styles.push('/src/yullo/styles/landing2.css')
          const html = await server.transformIndexHtml(req.url || '/', page ? renderYulloPage(template, page, styles) : template)
          res.setHeader('Content-Type', 'text/html; charset=utf-8')
          res.end(html)
        } catch (error) { next(error) }
      })
    },
  }, {
    name: 'yullo-public-pages',
    apply: 'build',
    buildStart() {
      this.emitFile({
        type: 'asset', fileName: yulloSocialPath,
        source: readFileSync(path.resolve(__dirname, 'src/yullo/assets/yullo-social.png')),
      })
      this.emitFile({
        type: 'asset', fileName: 'yullo/share.png',
        source: readFileSync(path.resolve(__dirname, 'src/assets/images/logos/yullo/yullo.png')),
      })
    },
    generateBundle: {
      // Copy the final entry so each page uses Vite's hashed assets and scripts.
      order: 'post',
      handler(_, bundle) {
        const entry = bundle['src/yullo/index.html']
        if (!entry || entry.type !== 'asset' || typeof entry.source !== 'string') {
          return this.error('Missing Yullo HTML entry')
        }
        for (const page of publicPages) {
          // Start loading this route's lazy view and layout before React mounts.
          const screen = page.key === 'home' ? 'YulloLanding' : page.key === 'profile-guides' ? 'YulloProfileGuides' : page.key === 'explore' ? 'YulloExplore' : 'YulloInfo'
          const preloads = page.key === 'home' || page.key === 'profile-guides' ? [screen] : [screen, 'YulloPublicLayout']
          const assets = new Set<string>()
          for (const chunk of Object.values(bundle)) {
            if (chunk.type !== 'chunk' || !preloads.includes(chunk.name)) continue
            assets.add('/' + chunk.fileName)
            chunk.viteMetadata?.importedCss.forEach(file => assets.add('/' + file))
          }
          this.emitFile({
            type: 'asset', fileName: `src/yullo/pages/${page.key}.html`,
            source: renderYulloPage(entry.source, page, [...assets]),
          })
        }
      },
    },
  }],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  build: {
    rollupOptions: {
      input: ['index.html', 'src/yullo/index.html'],
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          if (id.includes('/react/') || id.includes('/react-dom/') || id.includes('/react-router')) return 'vendor-react'
          if (id.includes('framer-motion')) return 'vendor-motion'
          if (id.includes('recharts') || id.includes('d3-')) return 'vendor-charts'
          if (id.includes('react-markdown') || id.includes('remark-') || id.includes('rehype-') || id.includes('katex')) return 'vendor-markdown'
          if (id.includes('lucide-react')) return 'vendor-icons'
          return undefined
        },
      },
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8001',
        changeOrigin: true,
        // Required for SSE (Server-Sent Events) — disables response buffering
        // so event-stream chunks are flushed to the browser immediately.
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq) => {
            // Tell the backend not to compress SSE responses
            proxyReq.setHeader('Accept-Encoding', 'identity')
          })
        },
      },
      // /space/public/* lives on the backend — proxy for local widget dev
      '/space/': {
        target: process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
      // Uploaded assets (chatbot logos, etc.) — served as static files by the backend
      '/uploads': {
        target: process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
  },
})

// Made with Bob
