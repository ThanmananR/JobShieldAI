import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, FileCheck2, FileText, Link2, ShieldAlert, UploadCloud, X } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import api, { messageFromError } from '../services/api'

export default function Scanner() {
  const [tab, setTab] = useState('text'), [text, setText] = useState(''), [url, setUrl] = useState(''), [file, setFile] = useState(null), [drag, setDrag] = useState(false), [busy, setBusy] = useState(false), [progress, setProgress] = useState(0), [error, setError] = useState(''), [success, setSuccess] = useState(''), [preview, setPreview] = useState('')
  const input = useRef(), navigate = useNavigate()
  useEffect(() => { if (file?.type.startsWith('image/')) { const objectUrl = URL.createObjectURL(file); setPreview(objectUrl); return () => URL.revokeObjectURL(objectUrl) } setPreview('') }, [file])
  function choose(selected) {
    setError(''); if (!selected) return
    const supported = ['application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'image/png', 'image/jpeg', 'image/webp'].includes(selected.type) || selected.name.toLowerCase().endsWith('.docx')
    if (!supported) { setError('Choose a PDF, DOCX, PNG, JPG or WebP file.'); return }
    if (selected.size > 10 * 1024 * 1024) { setError('File size must be under 10 MB.'); return }
    setFile(selected)
  }
  async function submit(event) {
    event.preventDefault(); setError(''); setSuccess(''); setBusy(true)
    try {
      let response
      if (tab === 'text') response = await api.post('/scanner/text', { content: text })
      else if (tab === 'url') response = await api.post('/scanner/url', { url })
      else {
        if (!file) throw new Error('Choose a file to continue.')
        const body = new FormData(); body.append('file', file)
        response = await api.post('/scanner/upload', body, { params: { category: 'job' }, headers: { 'Content-Type': 'multipart/form-data' }, onUploadProgress: event => setProgress(Math.round(event.loaded * 100 / (event.total || event.loaded))) })
      }
      setText(''); setUrl(''); setFile(null); setProgress(0)
      try { const run = await api.post(`/investigations/verification/${response.data.id}`); navigate(`/investigations/${run.data.id}`) }
      catch (runError) { setSuccess(`Submission #${response.data.id} is saved, but investigation could not start: ${messageFromError(runError)}`) }
    } catch (submitError) { setError(messageFromError(submitError)) } finally { setBusy(false) }
  }
  return <><div className="page-heading"><div><div className="eyebrow">INTELLIGENCE INTAKE</div><h1>Job posting scanner</h1><p className="muted">Submit a job post or message to start independent evidence checks.</p></div></div><div className="scanner-layout"><section className="panel scan-panel"><div className="scan-title"><div className="scan-shield"><FileCheck2 size={19}/></div><div><h2>What would you like to investigate?</h2><p>Agent checks start when your submission is saved.</p></div></div><div className="tabs"><button type="button" className={tab === 'text' ? 'selected' : ''} onClick={() => setTab('text')}><FileText size={16}/> Paste text</button><button type="button" className={tab === 'url' ? 'selected' : ''} onClick={() => setTab('url')}><Link2 size={16}/> Job URL</button><button type="button" className={tab === 'file' ? 'selected' : ''} onClick={() => setTab('file')}><UploadCloud size={16}/> Upload file</button></div><form onSubmit={submit}>
    {tab === 'text' && <label>Job description or recruiter message<textarea rows="9" required minLength="5" maxLength="50000" value={text} onChange={event => setText(event.target.value)} placeholder="Paste the job description, email, or message here…"/><small className="field-foot"><span>Include the complete message where possible.</span><span>{text.length.toLocaleString()} / 50,000</span></small></label>}
    {tab === 'url' && <label>Job posting URL<input type="url" required value={url} onChange={event => setUrl(event.target.value)} placeholder="https://careers.example.com/role"/><small>Public text pages are fetched under safety limits. Private and internal addresses are blocked.</small></label>}
    {tab === 'file' && <div className={`dropzone ${drag ? 'dragging' : ''} ${file ? 'has-file' : ''}`} onDragOver={event => { event.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={event => { event.preventDefault(); setDrag(false); choose(event.dataTransfer.files?.[0]) }} onClick={() => !file && input.current?.click()} role="button" tabIndex="0" onKeyDown={event => event.key === 'Enter' && !file && input.current?.click()}><input ref={input} type="file" hidden accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/png,image/jpeg,image/webp" onChange={event => choose(event.target.files?.[0])}/>{file ? <div className="chosen-file">{preview ? <img className="upload-preview" src={preview} alt="Selected screenshot preview"/> : <span className="file-badge"><FileText size={19}/></span>}<div><b>{file.name}</b><small>{(file.size / 1024 / 1024).toFixed(2)} MB · {file.type || 'Document'}</small></div><button type="button" className="icon-btn" aria-label="Remove file" onClick={event => { event.stopPropagation(); setFile(null) }}><X size={16}/></button></div> : <><div className="drop-icon"><UploadCloud size={23}/></div><b>Drop a file here, or <span>browse files</span></b><small>PDF, DOCX, PNG, JPG or WebP · Up to 10 MB</small></>}{busy && <div className="progress-track"><i style={{ width: `${progress}%` }}/></div>}</div>}
    {error && <div className="notice error"><X size={15}/>{error}</div>}{success && <div className="notice success"><CheckCircle2 size={16}/>{success}</div>}<button className="primary-btn submit-btn" disabled={busy}>{busy ? 'Saving submission…' : 'Save submission'} <span>→</span></button>
  </form></section><aside className="scan-aside"><div className="panel assurance-card"><div className="assure-icon"><ShieldAlert size={18}/></div><h3>Evidence is not a verdict</h3><p>Each finding carries its source and uncertainty. Missing AI or search providers are visible in the report.</p><div className="assure-line"><i/> Agent and evidence status included</div></div><div className="panel supported-card"><h3>Investigation sources</h3><div><FileText size={16}/> Text, PDF and DOCX <span>Available</span></div><div><Link2 size={16}/> Public job URLs <span>Safety checked</span></div><div><FileCheck2 size={16}/> Offer letters <span>Optional comparison</span></div><div><UploadCloud size={16}/> Screenshot OCR <span className="muted">Engine dependent</span></div><p>External web research and LLM analysis require backend keys. No source is claimed when a provider is unavailable.</p></div></aside></div></>
}
