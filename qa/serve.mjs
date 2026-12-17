// Static server for a frozen build snapshot (qa/build) so tests are not disrupted by dev-server reloads.
// Build: (in ../web) VITE_API_URL=http://localhost:8000 npx vite build --outDir ../qa/build --emptyOutDir
// Run:   node serve.mjs   -> http://localhost:4317   then APP_URL=http://localhost:4317 node journey.mjs ...
import http from 'node:http'
import fs from 'node:fs'
import path from 'node:path'
const root = path.resolve('build')
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.mp4': 'video/mp4', '.woff2': 'font/woff2', '.woff': 'font/woff', '.mp3': 'audio/mpeg' }
http.createServer((req, res) => {
  let p = path.join(root, decodeURIComponent(new URL(req.url, 'http://x').pathname))
  if (!p.startsWith(root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) p = path.join(root, 'index.html')
  res.writeHead(200, { 'Content-Type': types[path.extname(p)] || 'application/octet-stream' })
  fs.createReadStream(p).pipe(res)
}).listen(4317, () => console.log('serving build on http://localhost:4317'))
