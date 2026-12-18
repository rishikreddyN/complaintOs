import { BookOpen, CheckCircle2, CircleDot, FileSearch, Network, Sparkles } from 'lucide-react'
import { Eyebrow } from '../components/common/StatusPill'

const ledgerSteps = [
  ['Complaint received', 'A customer signal enters the canonical store.', CircleDot, 'open'],
  ['Investigation recorded', 'A hypothesis is preserved separately from the finding.', FileSearch, 'investigating'],
  ['Intervention attempted', 'The action and its result become historical evidence.', Network, 'temporary'],
  ['Outcome recorded', 'Successful, failed, temporary, or pending outcomes stay visible.', CheckCircle2, 'confirmed'],
  ['Experience retained', 'The recorded experience can inform future intelligence.', Sparkles, 'retained'],
]

export default function MemoryPage() {
  return <div className="dashboard-page"><div className="page-intro"><div><Eyebrow>ORGANIZATIONAL MEMORY</Eyebrow><h2>The ledger of what the system learned.</h2><p>Memory is assembled from canonical Supabase records. Hindsight experiences are retained after workflow events, but this ledger never invents them.</p></div></div><section className="ledger-panel"><div className="ledger-intro"><BookOpen size={22} /><div><strong>How memory accumulates</strong><p>Follow the evidence from the original complaint to the experience retained for future intelligence. Verified does not mean “certain”; it means the outcome was explicitly recorded as verified.</p></div></div><div className="ledger-timeline" aria-label="Memory accumulation sequence">{ledgerSteps.map(([title, copy, Icon, tone], i) => <div className="ledger-item" key={title}><div className={`ledger-node node-${tone}`}><Icon size={17} /></div><div className="ledger-copy"><span className="mono">0{i + 1}</span><h3>{title}</h3><p>{copy}</p></div>{i < ledgerSteps.length - 1 && <div className="ledger-connector" />}</div>)}</div></section><div className="source-note"><span className="live-dot" />Source boundary: Supabase canonical records · Hindsight memory is not independently verified</div></div>
}
