import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { Activity, Bell, Building2, ChevronLeft, ChevronRight, FileSearch, FileText, LayoutDashboard, LogOut, Menu, Settings, Shield, UserRoundCheck, X, BriefcaseBusiness } from 'lucide-react'
import { useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'

const links = [["Dashboard", "/", LayoutDashboard], ["Job scanner", "/scanner", FileSearch], ["Company checks", "/company", Building2], ["Recruiter checks", "/recruiter", UserRoundCheck], ["Offer letters", "/offers", FileText], ["Risk analysis", "/risk", Activity], ["History", "/history", FileSearch], ["Safety alerts", "/alerts", Bell], ["Career coach", "/career", BriefcaseBusiness]]
export default function Layout() {
  const [collapsed, setCollapsed] = useState(false), [mobile, setMobile] = useState(false)
  const { theme, setTheme, themes } = useTheme()
  const { user, signOut } = useAuth(), navigate = useNavigate()
  return <div className={`app-shell ${collapsed ? 'collapsed' : ''} ${mobile ? 'nav-open' : ''}`}>
    <aside className="sidebar"><div className="brand"><div className="brand-mark"><Shield size={19}/></div>{!collapsed && <><span>jobshield<span className="brand-ai">.ai</span></span><button className="icon-btn mobile-close" aria-label="Close navigation" onClick={()=>setMobile(false)}><X size={17}/></button></>}</div>
      <div className="nav-label">WORKSPACE</div><nav aria-label="Workspace navigation">{links.map(([label, path, Icon])=><NavLink key={path} to={path} end={path==='/'} title={collapsed?label:undefined} className={({isActive})=>`nav-link ${isActive?'active':''}`} onClick={()=>setMobile(false)}><Icon size={18}/>{!collapsed&&<span>{label}</span>}</NavLink>)}</nav>
      <div className="sidebar-bottom"><NavLink className="nav-link" to="/settings"><Settings size={18}/>{!collapsed&&<span>Settings</span>}</NavLink><div className="user-row"><div className="avatar">{user?.full_name?.[0]?.toUpperCase()}</div>{!collapsed&&<div className="user-meta"><b>{user?.full_name}</b><small>{user?.email}</small></div>}</div><button className="nav-link logout" onClick={()=>{signOut();navigate('/login')}}><LogOut size={18}/>{!collapsed&&<span>Sign out</span>}</button></div>
      <button className="collapse-btn" aria-label={collapsed?'Expand navigation':'Collapse navigation'} onClick={()=>setCollapsed(!collapsed)}>{collapsed?<ChevronRight size={17}/>:<ChevronLeft size={17}/>}</button></aside>
    <div className="main-column"><header className="topbar"><button className="icon-btn mobile-menu" aria-label="Open navigation" onClick={()=>setMobile(!mobile)}><Menu size={20}/></button><div className="breadcrumb">Workspace <span>/</span> <b>Overview</b></div><div className="top-actions"><span className="secure-pill"><i/> Secure workspace</span><select className="theme-quick" aria-label="Choose color theme" value={theme} onChange={event=>setTheme(event.target.value)}>{themes.map(option=><option key={option.id} value={option.id}>{option.name}</option>)}</select><div className="avatar top-avatar">{user?.full_name?.[0]?.toUpperCase()}</div></div></header><main className="content"><Outlet/></main><footer className="footer">JobShield AI <span>Â·</span> Recruitment safety workspace <span className="footer-note">Screening assessments are not proof of fraud.</span></footer></div>
    {mobile && <button className="scrim" onClick={()=>setMobile(false)} aria-label="Close navigation"/>}</div>
}
