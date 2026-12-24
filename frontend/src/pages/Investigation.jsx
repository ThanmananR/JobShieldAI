import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Activity, ArrowDownToLine, ArrowLeft, BookOpenCheck, Clock3, ExternalLink, FileText, Flame, ShieldAlert, ShieldCheck } from 'lucide-react'
import AgentActivity from '../components/AgentActivity'
import MarkdownContent from '../components/MarkdownContent'
import api, { messageFromError } from '../services/api'

const label = (value = '') => value.replaceAll('_', ' ')
const humanKey = value => value.replaceAll('_', ' ').replace(/\b\w/g, character => character.toUpperCase())
function evidenceCategory(item) {
  const statement = item.statement || ''
  if (statement.includes('Possible official careers source')) return 'Possible official careers source'
  if (statement.includes('Possible official company source')) return 'Possible official company source'
  if (statement.includes('Third-party recruitment source')) return 'Third-party recruitment source'
  if (statement.includes('Unrelated result')) return 'Unrelated result'
  if (statement.includes('Unverified public claim')) return 'Unverified public claim'
  if (item.evidence_type === 'public_search') return 'Public search result · unverified'
  if (item.evidence_type === 'submitted_content') return 'User-submitted content'
  if (item.evidence_type === 'model_assessment') return 'AI-generated suggestion'
  if (item.evidence_type === 'public_page') return 'Public page · ownership unverified'
  return humanKey(item.evidence_type)
}

export default function Investigation() {
  const { id } = useParams()
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [downloadBusy, setDownloadBusy] = useState('')
  const load = useCallback(async () => {
    try { const { data } = await api.get(`/investigations/${id}`); setReport(data); setError(''); return data }
    catch (requestError) { setError(messageFromError(requestError)); return null }
    finally { setLoading(false) }
  }, [id])
  useEffect(() => {
    let active = true, timer
    const tick = async () => { const data = await load(); if (active && data && ['queued', 'running'].includes(data.status)) timer = setTimeout(tick, 1800) }
    tick()
    return () => { active = false; clearTimeout(timer) }
  }, [load])
  async function download(format) {
    setDownloadBusy(format)
    try {
      const path = format === 'pdf' ? `/investigations/${id}/download/pdf` : `/investigations/${id}/download`
      const { data } = await api.get(path, { responseType: 'blob' })
      const url = URL.createObjectURL(data), anchor = document.createElement('a')
      anchor.href = url; anchor.download = `jobshield-investigation-${id}.${format}`; anchor.click(); URL.revokeObjectURL(url)
    } catch (requestError) { setError(messageFromError(requestError)) }
    finally { setDownloadBusy('') }
  }
  if (loading) return <div className="loading-card">Loading investigation report…</div>
  if (!report) return <div className="panel investigation-error"><ShieldAlert size={22}/><h2>Investigation unavailable</h2><p>{error || 'This report could not be loaded.'}</p><Link to="/history" className="text-link"><ArrowLeft size={15}/> Back to history</Link></div>

  const active = ['queued', 'running'].includes(report.status), risk = report.risk_category || 'insufficient_evidence'
  const fields = report.job_information || {}
  const headingDetails = [
    ['Company', report.company_information?.name || fields.company_name],
    ['Position', fields.job_title],
    ['Salary', fields.salary],
    ['Location', fields.location],
    ['Experience', fields.experience],
    ['Work mode', fields.work_mode],
  ].filter(([, value]) => value)
  return <>
    <header className="page-heading investigation-heading">
      <div className="investigation-heading-main">
        <Link to="/history" className="back-link"><ArrowLeft size={14}/> History</Link>
        <div className="eyebrow">INVESTIGATION #{report.id}</div>
        <h1>Investigation report</h1>
        <p className="muted">{report.submission.input_type} · Started {report.started_at ? new Date(report.started_at).toLocaleString() : 'just now'}</p>
        {headingDetails.length > 0 && <dl className="investigation-heading-details">{headingDetails.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>}
      </div>
      <div className="report-downloads" aria-label="Investigation report downloads">
        <button className="secondary-btn" onClick={() => download('pdf')} disabled={!!downloadBusy}><FileText size={15}/>{downloadBusy === 'pdf' ? 'Preparing PDF…' : 'Download PDF'}</button>
        <button className="secondary-btn" onClick={() => download('json')} disabled={!!downloadBusy}><ArrowDownToLine size={15}/>{downloadBusy === 'json' ? 'Preparing…' : 'Download JSON'}</button>
      </div>
    </header>
    {error && <div className="notice error">{error}</div>}
    {active && <div className="live-banner"><span className="live-pulse"/><div><b>Investigation in progress</b><small>Independent checks run concurrently. This page updates automatically.</small></div><span>{report.agents.filter(agent => ['completed', 'partial'].includes(agent.status)).length} / {report.agents.length} ready</span></div>}

    <div className="report-summary-grid">
      <section className={`panel risk-card risk-${risk}`}><div className="risk-card-top"><span className="risk-emblem"><Flame size={18}/></span><span className={`risk-category ${risk}`}>{label(risk)}</span></div><div className="risk-score">{report.risk_score == null ? '—' : report.risk_score}<small>{report.risk_score == null ? '' : '/100'}</small></div><p>{report.summary || 'The agents have not returned an assessment yet.'}</p><div className="confidence-row"><span>Confidence <b>{report.confidence == null ? '—' : `${Math.round(report.confidence * 100)}%`}</b></span><span>Evidence coverage <b>{Math.round((report.evidence_coverage || 0) * 100)}%</b></span></div></section>
      <section className="panel submission-card"><div className="report-panel-heading"><div className="report-heading-icon"><BookOpenCheck size={17}/></div><div><h2>Submitted information</h2><p>Original evidence is preserved separately from extracted fields.</p></div></div><div className="source-status-line"><span>Verification</span><b>{label(report.submission.verification_status)}</b></div><div className="source-status-line"><span>Processing</span><b>{label(report.submission.processing_status)}</b></div>{report.submission.related_verification_id && <div className="source-status-line"><span>Compared job</span><b>Submission #{report.submission.related_verification_id}</b></div>}<div className="source-text-label">Original submission</div><div className="source-text">{report.submission.original_input}</div>{report.submission.extracted_content && report.submission.extracted_content !== report.submission.original_input && <><div className="source-text-label">Extracted document or page text</div><div className="source-text extracted-source-text">{report.submission.extracted_content}</div></>}</section>
    </div>

    <div className="report-detail-grid"><section className="panel extracted-panel"><div className="report-panel-heading"><div className="report-heading-icon"><BookOpenCheck size={17}/></div><div><h2>Extracted job information</h2><p>Structured fields from original or processed text</p></div></div>{Object.keys(fields).length ? <dl className="extracted-fields">{Object.entries(fields).map(([key, value]) => <div key={key}><dt>{humanKey(key)}</dt><dd>{Array.isArray(value) ? value.join(', ') : value}</dd></div>)}</dl> : <p className="empty-evidence">No structured fields were extracted from readable text.</p>}</section><section className="panel extracted-panel"><div className="report-panel-heading"><div className="report-heading-icon"><ShieldAlert size={17}/></div><div><h2>Company information</h2><p>Identity status and submitted public page</p></div></div><dl className="extracted-fields"><div><dt>Company name</dt><dd>{report.company_information?.name || 'Not extracted'}</dd></div><div><dt>Identity check</dt><dd>{label(report.company_information?.identity_status || 'not independently verified')}</dd></div><div><dt>Website</dt><dd>{report.company_information?.website_display_status || 'Website not supplied.'}</dd></div><div><dt>Website access</dt><dd>{label(report.company_information?.website_verification_status || 'not checked')}</dd></div>{(report.company_information?.discovered_website || report.company_information?.final_url) && <div><dt>Website source</dt><dd><a href={report.company_information.discovered_website || report.company_information.final_url} target="_blank" rel="noreferrer noopener">{report.company_information.discovered_website || report.company_information.final_url}<ExternalLink size={13}/></a></dd></div>}</dl></section></div>

    <div className="report-detail-grid listing-check-grid">
      <section className="panel extracted-panel"><div className="report-panel-heading"><div className="report-heading-icon"><BookOpenCheck size={17}/></div><div><h2>Job listing verification</h2><p>Company identity, website access, and job-listing match are separate checks.</p></div></div><dl className="extracted-fields"><div><dt>Submitted Job ID</dt><dd>{report.company_information?.submitted_job_id || 'Not stated'}</dd></div><div><dt>Discovered Job IDs</dt><dd>{report.company_information?.discovered_job_ids?.length ? report.company_information.discovered_job_ids.join(', ') : 'None found'}</dd></div><div><dt>Exact match</dt><dd>{report.company_information?.exact_match === 'yes' ? 'Yes' : report.company_information?.exact_match === 'no' ? 'No' : 'Not established'}</dd></div><div><dt>Listing verification</dt><dd>{label(report.company_information?.job_listing_verification_status || 'not established')}</dd></div><div><dt>Experience requirement</dt><dd>{report.experience_information?.value || 'Not specified'}</dd></div><div><dt>Experience evidence</dt><dd>{report.experience_information?.evidence || 'No explicit experience requirement found in submitted text.'}{report.experience_information?.source_title && <small className="listing-source-caption">Source: {report.experience_information.source_title}</small>}</dd></div></dl><dl className="extracted-fields verification-boundaries"><div><dt>Company identity</dt><dd>{label(report.company_information?.identity_status || 'Not independently verified')}</dd></div><div><dt>Website accessible</dt><dd>{label(report.company_information?.website_verification_status || 'not checked')}</dd></div><div><dt>Domain ownership</dt><dd>{label(report.company_information?.website_ownership_status || 'not verified')}</dd></div><div><dt>Hiring authority</dt><dd>Not independently verified</dd></div></dl><p className="listing-explanation">{report.company_information?.job_listing_explanation || 'Exact listing match was not established by available evidence.'}</p>{report.company_information?.job_listing_checks?.length > 0 && <div className="job-listing-checks">{report.company_information.job_listing_checks.map((listing,index)=><article key={`${listing.source_url}-${index}`}><b>{listing.job_title || listing.source_title || 'Public job listing'}</b><span>Company: {listing.company || 'Not stated'} · Job ID: {listing.job_id || 'Not stated'} · Location: {listing.location || 'Not stated'}</span><span>Match: {listing.exact_match_status === 'exact_match' ? 'Yes' : listing.exact_match_status === 'mismatch' ? 'No' : 'Not established'} · {listing.relevance?.classification || 'Relevance not scored'}</span><p>{listing.explanation}</p>{listing.source_url && <a href={listing.source_url} target="_blank" rel="noreferrer noopener nofollow">Open source: {listing.source_url}<ExternalLink size={13}/></a>}<small>{listing.source_category}{listing.retrieved_at ? ` · Retrieved ${new Date(listing.retrieved_at).toLocaleString()}` : ''}</small></article>)}</div>}</section>
      <section className="panel extracted-panel"><div className="report-panel-heading"><div className="report-heading-icon"><ShieldCheck size={17}/></div><div><h2>Recruiter verification</h2><p>Submitted and independently discovered contacts are distinguished.</p></div></div><dl className="extracted-fields"><div><dt>Execution</dt><dd>{label(report.recruiter_information?.execution_status || 'not run')}</dd></div><div><dt>Verification</dt><dd>{label(report.recruiter_information?.verification_outcome || 'insufficient evidence')}</dd></div><div><dt>Recruiter name</dt><dd>{report.recruiter_information?.name || 'Not provided or independently found'}</dd></div><div><dt>Name source</dt><dd>{label(report.recruiter_information?.name_source || 'none')}</dd></div><div><dt>Attributable contacts</dt><dd>{report.recruiter_information?.email_count || 0} email(s), {report.recruiter_information?.phone_count || 0} phone(s)</dd></div><div><dt>Contact source</dt><dd>{report.recruiter_information?.contact_sources?.length ? report.recruiter_information.contact_sources.map(label).join(', ') : 'None found'}</dd></div></dl><p className="listing-explanation">{report.recruiter_information?.explanation || 'Recruiter contact details were not provided or independently found.'}</p></section>
    </div>
    <div className="report-content-grid"><section className="panel agent-panel"><div className="report-panel-heading"><div className="report-heading-icon"><Activity size={17}/></div><div><h2>Agent activity</h2><p>Execution state and elapsed time for this run</p></div><span className={`status-pill ${report.status}`}>{report.status}</span></div><AgentActivity agents={report.agents}/></section><section className="panel rec-panel"><div className="report-panel-heading"><div className="report-heading-icon"><ShieldCheck size={17}/></div><div><h2>Safety recommendations</h2><p>Practical actions based on available information</p></div></div>{(report.recommendations || []).map((item, index) => <div className="recommendation" key={index}><span>{String(index + 1).padStart(2, '0')}</span>{item}</div>)}<div className="assessment-note"><ShieldAlert size={15}/> A risk category is a screening assessment, not proof of fraud or a guarantee of safety.</div></section></div>

    <section className="panel indicators-panel"><div className="report-panel-heading"><div className="report-heading-icon"><Flame size={17}/></div><div><h2>Risk indicators</h2><p>Explainable factors included in the screening score</p></div></div>{report.risk_indicators?.length ? <div className="indicator-list">{report.risk_indicators.map((indicator, index) => <article key={`${indicator.label}-${index}`}><span className={`indicator-severity ${indicator.severity}`}>{indicator.severity}</span><div><b>{indicator.label}</b>{indicator.evidence && <blockquote>{indicator.evidence}</blockquote>}{indicator.source_url && <a href={indicator.source_url} target="_blank" rel="noreferrer noopener nofollow">Open supporting source<ExternalLink size={13}/></a>}</div><strong>{indicator.points} pts</strong></article>)}</div> : <p className="empty-evidence">No scored indicators were returned from completed checks.</p>}</section>

    <section className="panel evidence-panel"><div className="report-panel-heading"><div className="report-heading-icon"><ExternalLink size={17}/></div><div><h2>Findings and evidence</h2><p>Sources, verification status, and the agent responsible for each item.</p></div><span className="evidence-count">{report.evidence.length} evidence items</span></div>{report.evidence.length ? <div className="evidence-list">{report.evidence.map(item => <article className="evidence-item" key={item.id}><div className="evidence-item-top"><span className={`evidence-kind ${item.evidence_type}`}>{label(item.evidence_type)}</span><span className="evidence-source-category">{evidenceCategory(item)}</span><span className={item.is_verified_fact ? 'verified-tag' : 'unverified-tag'}>{item.is_verified_fact ? 'Verified fact' : 'Unverified source or claim'}</span><time>{new Date(item.retrieved_at).toLocaleString()}</time></div><h3>{item.source_title || humanKey(item.evidence_type)}</h3><MarkdownContent className="evidence-description">{item.statement}</MarkdownContent>{item.source_excerpt && <div className="evidence-quote"><span>Quoted or retrieved content</span><MarkdownContent>{item.source_excerpt}</MarkdownContent></div>}{item.source_url && <a className="evidence-link" href={item.source_url} target="_blank" rel="noreferrer noopener nofollow">Open source: {item.source_title || item.source_url}<ExternalLink size={13}/></a>}<small className="evidence-agent">Collected by {item.agent_name}</small></article>)}</div> : <div className="empty-evidence"><Clock3 size={18}/><span>Evidence will appear here as agents finish. If providers are unavailable, the report will state that clearly.</span></div>}</section>
    <section className="panel limitations-panel"><h2>Verification limitations</h2><ul>{(report.verification_limitations || []).map(item => <li key={item}>{item}</li>)}</ul></section>
  </>
}
