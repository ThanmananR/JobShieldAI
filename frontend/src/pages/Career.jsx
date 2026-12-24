import { useEffect, useState } from 'react'
import { ArrowRight, BriefcaseBusiness, CheckCircle2, FileText, History, Sparkles } from 'lucide-react'
import api, { messageFromError } from '../services/api'

function TextList({ title, items, emptyText }) {
  return <div className="career-list-block"><h4>{title}</h4>{items?.length ? <ul>{items.map((item, index) => <li key={`${title}-${index}`}>{item}</li>)}</ul> : <p className="career-muted">{emptyText}</p>}</div>
}

function CareerResult({ result }) {
  const resume = result.resume_analysis, eligibility = result.eligibility, gap = result.skill_gap, interview = result.interview_preparation
  const compared = Boolean(eligibility.comparison_available)
  return <section className="panel career-results" aria-labelledby="career-assessment-title">
    <header className="career-results-header"><div><div className="eyebrow">SAVED CAREER ASSESSMENT</div><h2 id="career-assessment-title">{result.role_title}</h2><p>Assessment #{result.id} · {new Date(result.created_at).toLocaleString()}</p></div><span className="career-assessment-mark"><CheckCircle2 size={18}/> Saved</span></header>
    <div className="career-assessment-grid">
      <article className="career-section-card"><header><span>01</span><div><h3>Resume analysis</h3><p>Skills identified directly in the resume text</p></div></header>
        <div className="career-data-row"><b>Experience stated</b><span>{resume.experience_years_detected == null ? 'No explicit duration detected' : `${resume.experience_years_detected} years stated in resume text`}</span></div>
        {resume.experience_years_detected != null && <small className="career-source-note">{resume.experience_source}</small>}
        <div className="career-skill-groups">{resume.skills_by_category?.length ? resume.skills_by_category.map(group => <div className="career-skill-group" key={group.category}><h4>{group.category}</h4><div className="career-skill-chips">{group.skills.map(skill => <span className="career-skill-chip" key={skill.id} title={skill.source}>{skill.name}</span>)}</div></div>) : <p className="career-muted">No skills from the current detection list were found.</p>}</div>
        <TextList title="Strengths in the text" items={resume.strengths} emptyText="No specific strengths were detected."/>
        <TextList title="Improvement areas" items={resume.improvement_areas} emptyText="No improvement areas were returned."/>
      </article>

      <article className="career-section-card"><header><span>02</span><div><h3>Eligibility comparison</h3><p>Skill comparison based on supplied job requirements</p></div></header>
        <div className="career-eligibility-status">{eligibility.result.replaceAll('_', ' ')}</div><p className="career-section-copy">{eligibility.explanation}</p>
        {compared ? <><TextList title="Matched requirements" items={eligibility.matched_criteria.map(skill => skill.replaceAll('_', ' '))} emptyText="No matched skills were detected."/><TextList title="Missing requirements" items={eligibility.missing_criteria.map(skill => skill.replaceAll('_', ' '))} emptyText="No missing skills were detected in the comparison."/></> : <div className="career-requirements-needed"><b>Job description needed</b><p>The resume skills are listed in Resume Analysis. Missing requirements cannot be determined until a job description is supplied.</p></div>}
      </article>

      <article className="career-section-card"><header><span>03</span><div><h3>Skill gap roadmap</h3><p>{compared ? 'Prioritized from the target role and job requirements' : 'A comparison requires job requirements'}</p></div></header>
        {compared ? gap.roadmap.length ? <ol className="career-roadmap">{gap.roadmap.map((item, index) => <li key={item.skill}><span className="career-roadmap-priority">{item.priority || `Priority ${index + 1}`}</span><b>{item.display_name || item.skill}</b><p>{item.step}</p></li>)}</ol> : <p className="career-muted">No missing skills were detected among the identifiable requirements.</p> : <p className="career-requirements-needed">Add a job description to receive a prioritized skill gap roadmap.</p>}
      </article>

      <article className="career-section-card"><header><span>04</span><div><h3>Interview preparation</h3><p>Practice prompts based on the target role and detected skills</p></div></header>
        <TextList title="Technical questions" items={interview.technical_questions} emptyText="No technical prompts were generated."/>
        <TextList title="HR questions" items={interview.hr_questions} emptyText="No HR prompts were generated."/>
        <div className="career-guidance"><b>Preparation guidance</b><p>{interview.guidance}</p></div>
      </article>
    </div>
    <p className="career-disclaimer">Skills and experience are detected from document text. They are not independently verified and do not determine formal eligibility.</p>
  </section>
}

export default function Career() {
  const [file, setFile] = useState(null), [role, setRole] = useState(''), [job, setJob] = useState('')
  const [result, setResult] = useState(null), [history, setHistory] = useState([]), [error, setError] = useState('')
  const [busy, setBusy] = useState(false), [historyLoading, setHistoryLoading] = useState(true)
  useEffect(() => {
    let active = true
    api.get('/career').then(({ data }) => { if (active) setHistory(data) })
      .catch(e => { if (active) setError(messageFromError(e)) })
      .finally(() => { if (active) setHistoryLoading(false) })
    return () => { active = false }
  }, [])
  async function submit(event) {
    event.preventDefault(); setError(''); setBusy(true)
    try {
      if (!file) throw new Error('Choose a PDF or DOCX resume first.')
      const body = new FormData(); body.append('file', file); body.append('role_title', role.trim() || 'Target role'); body.append('job_description', job)
      const { data } = await api.post('/career/analyze', body, { headers: { 'Content-Type': 'multipart/form-data' } })
      setResult(data); setHistory(current => [data, ...current.filter(item => item.id !== data.id)])
    } catch (e) { setError(messageFromError(e)) } finally { setBusy(false) }
  }
  return <>
    <div className="page-heading career-page-heading"><div><div className="eyebrow">CAREER DEVELOPMENT</div><h1>Career coach</h1><p className="muted">Review resume evidence, compare a role, plan skill development and practise interview questions.</p></div><span className="module-icon"><BriefcaseBusiness size={20}/></span></div>
    <div className="career-layout">
      <section className="panel career-form-panel"><div className="career-form-heading"><span className="module-icon"><FileText size={19}/></span><div><h2>Resume and role review</h2><p>Your private resume file and extracted assessment are saved to your account.</p></div></div>
        <form onSubmit={submit} className="career-form">
          <label htmlFor="career-resume">Resume (PDF or DOCX)</label>
          <div className="career-upload-control"><FileText size={18}/><input id="career-resume" type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={event => setFile(event.target.files?.[0] || null)}/></div>
          <p className="career-file-name">{file ? `Selected file: ${file.name}` : 'Choose a text-based PDF or DOCX · Maximum 10 MB'}</p>
          <label htmlFor="career-role">Target role</label><input id="career-role" value={role} onChange={event => setRole(event.target.value)} placeholder="e.g. Backend Engineer"/>
          <label htmlFor="career-job">Job description (optional)</label><textarea id="career-job" rows="8" value={job} onChange={event => setJob(event.target.value)} placeholder="Paste role requirements for a meaningful eligibility and skill gap comparison."/>
          {!job.trim() && <p className="career-field-note">Without a job description, the coach will analyse resume skills but will mark eligibility comparison as limited.</p>}
          {error && <div className="notice error" role="alert">{error}</div>}
          <button className="primary-btn career-submit" disabled={busy}>{busy ? 'Analyzing resume…' : 'Analyze career fit'} <ArrowRight size={16}/></button>
        </form>
      </section>
      <aside className="panel career-evidence-panel"><div className="assure-icon"><Sparkles size={18}/></div><h2>Evidence from your resume</h2><p>Detected skills and stated experience come from uploaded document text. They are not verified credentials or employment history.</p><div className="career-evidence-note"><b>For a useful comparison</b><span>Add the target job description to compare listed skills and see what appears to be missing.</span></div></aside>
    </div>
    <section className="panel career-history-panel"><header><div className="career-history-title"><History size={17}/><div><h2>Saved assessments</h2><p>Private career reviews saved to your account</p></div></div><span>{history.length} saved</span></header>
      {historyLoading ? <p className="career-muted">Loading saved assessments…</p> : history.length ? <div className="career-history-list">{history.map(item => <button className={`career-history-item ${result?.id === item.id ? 'selected' : ''}`} type="button" key={item.id} onClick={() => { setResult(item); setError('') }}><span><b>{item.role_title}</b><small>Assessment #{item.id} · {new Date(item.created_at).toLocaleString()}</small></span><span className="career-history-status">{item.eligibility?.result?.replaceAll('_', ' ') || 'Saved'}</span></button>)}</div> : <p className="career-muted">No saved assessments yet. Upload a resume to create your first review.</p>}
    </section>
    {result && <CareerResult result={result}/>}
  </>
}
