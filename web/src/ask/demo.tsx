import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/dm-sans'
import '@fontsource/barlow-condensed/800.css'
import '../style.css'
import { AskPlayer } from './AskPlayer'
import type { AskMark } from './AskPlayer'

const q = new URLSearchParams(location.search)
const id = q.get('id') ?? '#P16'
const t = Number(q.get('t') ?? 1015.7)

function Demo() {
  const [marks, setMarks] = useState<AskMark[]>([])
  return <div style={{ display: 'flex', flexWrap: 'wrap', gap: 24, padding: 16, alignItems: 'flex-start' }}>
    <section className="monitor" style={{ flex: '1 1 340px', maxWidth: 440 }}>
      <div className="eyebrow">Player monitor · demo harness</div>
      <h2>{id}</h2>
      <AskPlayer playerId={id} t={t} name={q.get('name') ?? undefined} onDraw={m => setMarks(m)} />
    </section>
    <pre data-testid="marks" style={{ flex: '1 1 300px', fontSize: 12, color: '#A7A9AC', whiteSpace: 'pre-wrap' }}>
      onDraw marks: {JSON.stringify(marks, null, 1)}
    </pre>
  </div>
}

createRoot(document.getElementById('root')!).render(<Demo />)
