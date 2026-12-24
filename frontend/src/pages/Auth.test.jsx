import { beforeEach, describe,it,expect,vi } from 'vitest'
import { fireEvent, render,screen,waitFor } from '@testing-library/react'
import { MemoryRouter,Route,Routes } from 'react-router-dom'
import { AuthProvider } from '../context/AuthContext'
import Auth from './Auth'
import api from '../services/api'
vi.mock('../services/api',()=>({default:{post:vi.fn()},messageFromError:(error)=>error?.response?.data?.detail||'Something went wrong. Please try again.'}))
const routerFlags={v7_startTransition:true,v7_relativeSplatPath:true}
describe('authentication screens',()=>{
 beforeEach(()=>{localStorage.clear();vi.clearAllMocks()})
 it('renders the sign in form and navigates to registration',async()=>{render(<MemoryRouter future={routerFlags} initialEntries={['/login']}><AuthProvider><Routes><Route path="/login" element={<Auth/>}/><Route path="/register" element={<Auth register/>}/></Routes></AuthProvider></MemoryRouter>);expect(screen.getByRole('heading',{name:'Welcome back'})).toBeInTheDocument();expect(screen.getByLabelText('Email address')).toBeInTheDocument();fireEvent.click(screen.getByRole('link',{name:'Create account'}));expect(await screen.findByRole('heading',{name:'Create your account'})).toBeInTheDocument()})
 it('shows a useful API error after a failed login',async()=>{api.post.mockRejectedValueOnce({response:{data:{detail:'Email or password is incorrect'}}});render(<MemoryRouter future={routerFlags}><AuthProvider><Auth/></AuthProvider></MemoryRouter>);fireEvent.change(screen.getByLabelText('Email address'),{target:{value:'person@example.com'}});fireEvent.change(screen.getByLabelText('Password'),{target:{value:'wrong-password'}});fireEvent.click(screen.getByRole('button',{name:/sign in/i}));expect(await screen.findByText('Email or password is incorrect')).toBeInTheDocument();await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/auth/login',{email:'person@example.com',full_name:'',password:'wrong-password'}))})
 it('requires a valid email and reports the ten character registration password minimum',()=>{render(<MemoryRouter future={routerFlags}><AuthProvider><Auth register/></AuthProvider></MemoryRouter>);expect(screen.getByLabelText(/^Email address$/)).toHaveAttribute('type','email');expect(screen.getAllByLabelText('Password',{exact:false})[0]).toHaveAttribute('minLength','10');expect(screen.getByText('Use at least 10 characters.')).toBeInTheDocument()})
})
