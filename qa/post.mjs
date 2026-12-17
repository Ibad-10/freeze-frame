// Insert a message at the top of an INBOX (below its title line). Usage: node post.mjs <inbox> <file-with-message>
import fs from 'node:fs'
const [inbox, msgFile] = process.argv.slice(2)
const msg = fs.readFileSync(msgFile, 'utf8').trim() + '\n\n'
const cur = fs.existsSync(inbox) ? fs.readFileSync(inbox, 'utf8') : '# Messages (newest first)\n'
const lines = cur.split('\n')
const i = lines[0].startsWith('# ') ? 1 : 0
const rest = lines.slice(i).join('\n').replace(/^\n+/, '')
fs.writeFileSync(inbox, lines.slice(0, i).join('\n') + (i ? '\n\n' : '') + msg + rest)
