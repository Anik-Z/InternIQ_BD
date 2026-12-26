'use client';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  BriefcaseBusiness,
  Building2,
  CalendarDays,
  CheckCircle2,
  Clock3,
  ExternalLink,
  GraduationCap,
  LogOut,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
  XCircle,
} from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
const TOKEN_KEY = 'interniq_university_token';

class RequestError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function errorText(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
  if (detail && typeof detail === 'object') return detail.message || detail.code || JSON.stringify(detail);
  return payload?.message || fallback;
}

async function request(path: string, token: string, options: RequestInit = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
      ...(options.headers || {}),
    },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new RequestError(errorText(data, `Request failed (${response.status})`), response.status);
  return data;
}

function formatDate(value?: string | null): string {
  if (!value) return 'Not scheduled';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

const serviceLabels: Record<string, string> = {
  workshop: 'Workshop', advising: 'Advising', resource: 'Resource', event: 'Event',
};
const programLabels: Record<string, string> = {
  career_fair: 'Career fair', recruitment_drive: 'Recruitment drive', hackathon: 'Hackathon',
  mentorship: 'Mentorship', workshop: 'Workshop', other: 'Campus program',
};

const initialRegisterForm = {
  full_name: '', email: '', password: '', university_name: '',
  location: 'Dhaka, Bangladesh', website: 'https://', description: '',
};
const initialServiceForm = {
  title: '', service_type: 'workshop',
  description: '', url: '', location: '', scheduled_at: '', is_published: true,
};
const initialListingForm = {
  company_id: '', title: '', category: 'Technology', location: 'Dhaka, Bangladesh',
  work_mode: 'On-site', stipend: 'Not disclosed', duration: '3 months', deadline: '31 December',
  description: '', skills: '', source_url: '', expires_at: '',
};
const initialProgramForm = {
  title: '', description: '', program_type: 'career_fair', starts_at: '', ends_at: '',
  location: '', mode: 'On-campus', capacity: '', skills: '', company_id: '', status: 'draft',
};

export default function UniversityPortal() {
  const [token, setToken] = useState('');
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [dashboard, setDashboard] = useState<any>(null);
  const [verifications, setVerifications] = useState<any[]>([]);
  const [services, setServices] = useState<any[]>([]);
  const [listings, setListings] = useState<any[]>([]);
  const [programs, setPrograms] = useState<any[]>([]);
  const [companies, setCompanies] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState('verifications');
  const [verificationFilter, setVerificationFilter] = useState('all');
  const [rosterProgramId, setRosterProgramId] = useState('');
  const [rosterRows, setRosterRows] = useState<any[]>([]);
  const [busy, setBusy] = useState('');
  const [toast, setToast] = useState('');
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [registerForm, setRegisterForm] = useState({ ...initialRegisterForm });
  const [serviceForm, setServiceForm] = useState({ ...initialServiceForm });
  const [listingForm, setListingForm] = useState({ ...initialListingForm });
  const [programForm, setProgramForm] = useState({ ...initialProgramForm });

  const flash = (message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(''), 3600);
  };

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setToken('');
    setDashboard(null);
    setVerifications([]);
    setServices([]);
    setListings([]);
    setPrograms([]);
    setCompanies([]);
    setRosterProgramId('');
    setRosterRows([]);
    setAuthError('');
  };

  const loadAll = useCallback(async (activeToken: string) => {
    const dash = await request('/university/dashboard', activeToken);
    setDashboard(dash);
    if (!(dash?.university?.is_verified && dash?.university?.is_active)) {
      setVerifications([]);
      setServices([]);
      setListings([]);
      setPrograms([]);
      setCompanies([]);
      return dash;
    }
    const [ver, serv, list, progs, companyResponse] = await Promise.all([
      request('/university/verifications', activeToken),
      request('/university/career-services', activeToken),
      request('/university/listings', activeToken),
      request('/university/programs', activeToken),
      fetch(`${API}/companies?limit=100`).then((response) => response.json()).catch(() => []),
    ]);
    setVerifications(Array.isArray(ver) ? ver : []);
    setServices(Array.isArray(serv) ? serv : []);
    setListings(Array.isArray(list) ? list : []);
    setPrograms(Array.isArray(progs) ? progs : []);
    const companyRows = Array.isArray(companyResponse) ? companyResponse : [];
    setCompanies(companyRows.filter((company: any) => company.is_verified && company.is_active));
    return dash;
  }, []);

  useEffect(() => {
    const saved = localStorage.getItem(TOKEN_KEY);
    if (saved) setToken(saved);
    else setCheckingAuth(false);
  }, []);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    (async () => {
      try {
        await loadAll(token);
        if (!cancelled) setAuthError('');
      } catch (error: any) {
        if (cancelled) return;
        if (error?.status === 401 || error?.status === 403) {
          localStorage.removeItem(TOKEN_KEY);
          setToken('');
          setDashboard(null);
          setAuthError('Your university session expired or this account cannot access the portal. Please sign in again.');
        } else {
          setAuthError(error?.message || 'Could not load university portal data.');
        }
      } finally {
        if (!cancelled) setCheckingAuth(false);
      }
    })();
    return () => { cancelled = true; };
  }, [token, loadAll]);

  const retryLoad = async () => {
    if (!token) return;
    setCheckingAuth(true);
    setAuthError('');
    try {
      await loadAll(token);
    } catch (error: any) {
      if (error?.status === 401 || error?.status === 403) logout();
      else setAuthError(error?.message || 'Could not load university portal data.');
    } finally {
      setCheckingAuth(false);
    }
  };

  const refresh = async () => {
    if (!token) return;
    try {
      await loadAll(token);
    } catch (error: any) {
      if (error?.status === 401 || error?.status === 403) logout();
      else flash(error?.message || 'Could not refresh portal data.');
    }
  };

  const perform = async (key: string, action: () => Promise<any>, success: string): Promise<boolean> => {
    if (busy) return false;
    setBusy(key);
    try {
      await action();
      await loadAll(token);
      flash(success);
      return true;
    } catch (error: any) {
      if (error?.status === 401 || error?.status === 403) logout();
      else flash(error?.message || 'Action failed.');
      return false;
    } finally {
      setBusy('');
    }
  };

  const doLogin = async (event: FormEvent) => {
    event.preventDefault();
    if (authBusy) return;
    setAuthBusy(true);
    setAuthError('');
    try {
      const response = await fetch(`${API}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: loginEmail, password: loginPassword }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(data, 'Login failed'));
      if (data?.user?.role !== 'university') {
        throw new Error('Use a university representative account. Students verify from the student workspace.');
      }
      localStorage.setItem(TOKEN_KEY, data.access_token);
      setCheckingAuth(true);
      setLoginPassword('');
      setToken(data.access_token);
    } catch (error: any) {
      setAuthError(error?.message || 'Unable to sign in.');
    } finally {
      setAuthBusy(false);
    }
  };

  const doRegister = async (event: FormEvent) => {
    event.preventDefault();
    if (authBusy) return;
    setAuthBusy(true);
    setAuthError('');
    try {
      const response = await fetch(`${API}/universities/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(registerForm),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(errorText(data, 'University registration failed'));
      localStorage.setItem(TOKEN_KEY, data.access_token);
      setRegisterForm({ ...initialRegisterForm });
      setCheckingAuth(true);
      setToken(data.access_token);
      flash('University account created. An InternIQ BD admin must approve it before campus management unlocks.');
    } catch (error: any) {
      setAuthError(error?.message || 'Unable to register university.');
    } finally {
      setAuthBusy(false);
    }
  };

  const decideVerification = (row: any, status: 'verified' | 'rejected') => {
    const reason = window.prompt(
      status === 'verified'
        ? `Approve ${row.student_name}? Optional reviewer note:`
        : `Reject ${row.student_name}? Reason:`,
      '',
    );
    if (reason === null) return;
    if (status === 'rejected' && !reason.trim()) {
      flash('A rejection reason is required.');
      return;
    }
    void perform(
      `verification-${row.id}`,
      () => request(`/university/verifications/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ status, reason: reason.trim() }),
      }),
      status === 'verified' ? `${row.student_name} verified.` : `${row.student_name}'s request rejected.`,
    );
  };

  const createService = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    const ok = await perform(
      'service-create',
      () => request('/university/career-services', token, {
        method: 'POST',
        body: JSON.stringify({
          ...serviceForm,
          title: serviceForm.title.trim(),
          description: serviceForm.description.trim(),
          url: serviceForm.url.trim(),
          location: serviceForm.location.trim(),
          scheduled_at: serviceForm.scheduled_at.trim() || null,
        }),
      }),
      'Career service saved.',
    );
    if (ok) setServiceForm({ ...initialServiceForm });
  };

  const editService = (row: any) => {
    const title = window.prompt('Service title', row.title);
    if (title === null) return;
    const description = window.prompt('Description', row.description);
    if (description === null) return;
    const url = window.prompt('HTTPS URL (optional)', row.url || '');
    if (url === null) return;
    const location = window.prompt('Location (optional)', row.location || '');
    if (location === null) return;
    const scheduled = window.prompt('Scheduled date/time (ISO-8601, blank to clear)', row.scheduled_at || '');
    if (scheduled === null) return;
    void perform(
      `service-edit-${row.id}`,
      () => request(`/university/career-services/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ title, description, url: url.trim(), location, scheduled_at: scheduled.trim() || '' }),
      }),
      'Career service updated.',
    );
  };

  const toggleServicePublish = (row: any) => {
    void perform(
      `service-toggle-${row.id}`,
      () => request(`/university/career-services/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ is_published: !row.is_published }),
      }),
      row.is_published ? 'Career service hidden from students.' : 'Career service published to verified students.',
    );
  };

  const deleteService = (row: any) => {
    if (!window.confirm(`Delete "${row.title}"? This cannot be undone.`)) return;
    void perform(
      `service-delete-${row.id}`,
      () => request(`/university/career-services/${row.id}`, token, { method: 'DELETE' }),
      'Career service deleted.',
    );
  };

  const createListing = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    const ok = await perform(
      'listing-create',
      () => request('/university/listings', token, {
        method: 'POST',
        body: JSON.stringify({
          ...listingForm,
          title: listingForm.title.trim(),
          category: listingForm.category.trim(),
          description: listingForm.description.trim(),
          skills: listingForm.skills.split(',').map((item) => item.trim()).filter(Boolean),
          expires_at: listingForm.expires_at.trim() || null,
        }),
      }),
      'Campus listing submitted for admin verification.',
    );
    if (ok) {
      setListingForm({
        ...initialListingForm,
        company_id: listingForm.company_id,
      });
      setActiveTab('listings');
    }
  };

  const updateListingStatus = (row: any, status: string) => {
    void perform(
      `listing-status-${row.id}`,
      () => request(`/university/listings/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }),
      `Campus listing marked ${status}.`,
    );
  };

  const editListing = (row: any) => {
    const title = window.prompt('Listing title', row.title);
    if (title === null) return;
    const description = window.prompt('Description', row.description);
    if (description === null) return;
    const deadline = window.prompt('Application deadline (display text)', row.deadline);
    if (deadline === null) return;
    const expiry = window.prompt('Expiry timestamp (ISO-8601, blank = no automatic expiry)', row.expires_at || '');
    if (expiry === null) return;
    if (!window.confirm('Saving content changes resets this listing to pending admin verification. Continue?')) return;
    void perform(
      `listing-edit-${row.id}`,
      () => request(`/university/listings/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ title, description, deadline, expires_at: expiry.trim() || null }),
      }),
      'Campus listing updated and submitted for fresh admin verification.',
    );
  };

  const createProgram = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    const ok = await perform(
      'program-create',
      () => request('/university/programs', token, {
        method: 'POST',
        body: JSON.stringify({
          title: programForm.title.trim(),
          description: programForm.description.trim(),
          program_type: programForm.program_type,
          starts_at: programForm.starts_at,
          ends_at: programForm.ends_at.trim() || null,
          location: programForm.location.trim(),
          mode: programForm.mode.trim(),
          capacity: programForm.capacity.trim() ? Number(programForm.capacity) : null,
          skills: programForm.skills.split(',').map((item) => item.trim()).filter(Boolean),
          company_id: programForm.company_id || null,
          status: programForm.status,
        }),
      }),
      'Campus program saved.',
    );
    if (ok) setProgramForm({ ...initialProgramForm });
  };

  const updateProgramStatus = (row: any, status: string) => {
    void perform(
      `program-status-${row.id}`,
      () => request(`/university/programs/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      }),
      `Campus program marked ${status}.`,
    );
  };

  const editProgram = (row: any) => {
    const title = window.prompt('Program title', row.title);
    if (title === null) return;
    const description = window.prompt('Program description', row.description);
    if (description === null) return;
    const location = window.prompt('Location', row.location || '');
    if (location === null) return;
    void perform(
      `program-edit-${row.id}`,
      () => request(`/university/programs/${row.id}`, token, {
        method: 'PATCH',
        body: JSON.stringify({ title, description, location }),
      }),
      'Campus program updated.',
    );
  };

  const toggleRoster = async (programId: string) => {
    if (rosterProgramId === programId) {
      setRosterProgramId('');
      setRosterRows([]);
      return;
    }
    setRosterProgramId(programId);
    setRosterRows([]);
    try {
      const rows = await request(`/university/programs/${programId}/registrations`, token);
      setRosterRows(Array.isArray(rows) ? rows : []);
    } catch (error: any) {
      if (error?.status === 401 || error?.status === 403) logout();
      else flash(error?.message || 'Could not load program registrations.');
      setRosterProgramId('');
    }
  };

  if (checkingAuth || (token && !dashboard)) {
    return (
      <div className="min-h-screen grid place-items-center bg-[#f6f8fc] p-6">
        <div className="panel text-center max-w-md w-full">
          <div className="mx-auto h-12 w-12 rounded-2xl bg-indigo-600 text-white grid place-items-center"><GraduationCap size={24} /></div>
          <h2 className="font-display text-lg font-extrabold mt-4">University career services portal</h2>
          <p className="text-xs text-slate-500 mt-2">
            {authError ? 'The portal could not be loaded.' : 'Loading your university workspace...'}
          </p>
          {authError && <p className="text-xs text-rose-600 mt-3">{authError}</p>}
          {authError && token && (
            <div className="flex flex-wrap justify-center gap-2 mt-4">
              <button className="primary-btn" onClick={retryLoad}><RefreshCw size={13} /> Retry</button>
              <button className="secondary-btn" onClick={logout}>Sign out</button>
            </div>
          )}
          {!token && (
            <a href="/" className="inline-flex items-center gap-2 text-xs font-bold text-indigo-600 mt-4">
              <ArrowLeft size={13} /> Back to InternIQ BD
            </a>
          )}
        </div>
      </div>
    );
  }

  if (!token) {
    return (
      <div className="min-h-screen grid lg:grid-cols-2 bg-[#f6f8fc]">
        <div className="hidden lg:flex flex-col justify-between p-12 text-white relative overflow-hidden"
             style={{ background: 'linear-gradient(145deg,#111d33,#243c68 62%,#5369c9)' }}>
          <div className="relative flex items-center gap-3">
            <div className="h-11 w-11 rounded-2xl bg-white/15 grid place-items-center"><GraduationCap size={23} /></div>
            <div>
              <div className="font-display font-extrabold text-xl">InternIQ BD</div>
              <div className="text-[9px] tracking-[2px] text-blue-100/60">UNIVERSITY CAREER SERVICES</div>
            </div>
          </div>
          <div className="relative max-w-lg">
            <div className="text-xs uppercase tracking-[2px] text-blue-200 font-bold">Campus &amp; university integration</div>
            <h1 className="font-display text-5xl leading-[1.13] font-extrabold mt-5 tracking-[-2px]">
              Bring your campus <span className="text-[#b9f1d9]">closer</span> to the right opportunities.
            </h1>
            <p className="text-blue-100/70 mt-6 leading-7 text-sm max-w-md">
              Verify your students, publish career services and run campus recruitment programs from one
              approval-gated workspace. Campus-only listings still pass InternIQ BD admin verification.
            </p>
            <div className="flex gap-8 mt-10">
              <div><div className="font-display text-2xl font-extrabold">01</div><div className="text-[10px] text-blue-100/60 mt-1">VERIFY STUDENTS</div></div>
              <div><div className="font-display text-2xl font-extrabold">02</div><div className="text-[10px] text-blue-100/60 mt-1">SHARE SERVICES</div></div>
              <div><div className="font-display text-2xl font-extrabold">03</div><div className="text-[10px] text-blue-100/60 mt-1">RUN PROGRAMS</div></div>
            </div>
          </div>
          <div className="relative text-[10px] text-blue-100/40">CAREER SERVICES OFFICE WORKSPACE</div>
        </div>
        <div className="flex items-center justify-center p-6 sm:p-12">
          <div className="w-full max-w-[460px]">
            <a href="/" className="inline-flex items-center gap-2 text-xs font-bold text-indigo-600 mb-8">
              <ArrowLeft size={13} /> Student &amp; admin sign in
            </a>
            <div className="lg:hidden flex items-center gap-3 mb-8">
              <div className="h-10 w-10 rounded-xl bg-indigo-600 text-white grid place-items-center"><GraduationCap size={20} /></div>
              <span className="font-display font-extrabold text-xl">University portal</span>
            </div>
            <div className="text-xs font-bold tracking-[1.8px] text-indigo-600 uppercase">
              {authMode === 'login' ? 'UNIVERSITY REPRESENTATIVE' : 'REGISTER UNIVERSITY'}
            </div>
            <h2 className="font-display text-3xl font-extrabold tracking-[-1px] mt-2">
              {authMode === 'login' ? 'Sign in to your campus workspace.' : 'Create your university account.'}
            </h2>
            <p className="text-sm text-slate-500 mt-3 mb-8">
              {authMode === 'login'
                ? 'Manage student verifications, career services and campus programs.'
                : 'New university accounts start pending review. An InternIQ BD admin approves access.'}
            </p>
            {authMode === 'login' ? (
              <form onSubmit={doLogin}>
                <label className="block text-xs font-bold text-slate-600 mb-2">University email</label>
                <input className="field mb-5" type="email" value={loginEmail}
                       onChange={(event) => setLoginEmail(event.target.value)} required />
                <label className="block text-xs font-bold text-slate-600 mb-2">Password</label>
                <input className="field" type="password" value={loginPassword}
                       onChange={(event) => setLoginPassword(event.target.value)} required />
                <button disabled={authBusy} className="primary-btn w-full mt-6 h-11 disabled:opacity-60">
                  {authBusy ? 'Please wait...' : 'Sign in'} <ArrowRight size={15} />
                </button>
              </form>
            ) : (
              <form onSubmit={doRegister} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-2">University name</label>
                  <input className="field" value={registerForm.university_name} required minLength={2} maxLength={180}
                         onChange={(event) => setRegisterForm({ ...registerForm, university_name: event.target.value })} />
                </div>
                <div className="grid sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-bold text-slate-600 mb-2">Representative name</label>
                    <input className="field" value={registerForm.full_name} required minLength={2} maxLength={160}
                           onChange={(event) => setRegisterForm({ ...registerForm, full_name: event.target.value })} />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-600 mb-2">Location</label>
                    <input className="field" value={registerForm.location} maxLength={180}
                           onChange={(event) => setRegisterForm({ ...registerForm, location: event.target.value })} />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-2">Work email</label>
                  <input className="field" type="email" value={registerForm.email} required
                         onChange={(event) => setRegisterForm({ ...registerForm, email: event.target.value })} />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-2">Password (10+ characters)</label>
                  <input className="field" type="password" value={registerForm.password} required minLength={10} maxLength={128}
                         onChange={(event) => setRegisterForm({ ...registerForm, password: event.target.value })} />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-2">Website</label>
                  <input className="field" value={registerForm.website} required minLength={8} maxLength={500}
                         onChange={(event) => setRegisterForm({ ...registerForm, website: event.target.value })} />
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-2">Institution overview (30+ characters)</label>
                  <textarea className="field h-24 py-2" value={registerForm.description} required minLength={30} maxLength={10000}
                            onChange={(event) => setRegisterForm({ ...registerForm, description: event.target.value })} />
                </div>
                <button disabled={authBusy} className="primary-btn w-full h-11 disabled:opacity-60">
                  {authBusy ? 'Please wait...' : 'Create university account'} <ArrowRight size={15} />
                </button>
              </form>
            )}
            {authError && <p className="text-xs text-rose-600 mt-4">{authError}</p>}
            <button type="button" className="text-xs text-indigo-600 font-bold mt-5 w-full"
                    onClick={() => { setAuthMode(authMode === 'login' ? 'register' : 'login'); setAuthError(''); }}>
              {authMode === 'login' ? 'New university? Register your career services office' : 'Already registered? Sign in'}
            </button>
            <div className="mt-7 p-4 rounded-xl bg-indigo-50 border border-indigo-100 text-[11px] text-slate-600 leading-5">
              Students: verification is requested from <b>Student workspace → Campus &amp; university</b>.
              Recruiters and companies continue to use the recruiter portal.
            </div>
          </div>
        </div>
      </div>
    );
  }

  const university = dashboard?.university;
  const metrics = dashboard?.metrics || {};
  const approved = Boolean(university?.is_verified && university?.is_active);
  const filteredVerifications = verificationFilter === 'all'
    ? verifications
    : verifications.filter((row) => row.status === verificationFilter);
  const tabs = [
    { id: 'verifications', label: 'Verification queue', icon: ShieldCheck, count: verifications.length },
    { id: 'services', label: 'Career services', icon: BriefcaseBusiness, count: services.length },
    { id: 'listings', label: 'Campus listings', icon: Building2, count: listings.length },
    { id: 'programs', label: 'Campus programs', icon: CalendarDays, count: programs.length },
  ];

  return (
    <div className="min-h-screen bg-[#f5f7fb]">
      <header className="text-white" style={{ background: 'linear-gradient(112deg,#172642 0%,#263d68 55%,#3d56a1 100%)' }}>
        <div className="max-w-7xl mx-auto px-5 py-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-11 w-11 rounded-2xl bg-white/15 grid place-items-center"><GraduationCap size={23} /></div>
            <div>
              <div className="font-display font-extrabold text-lg leading-tight">{university?.name}</div>
              <div className="text-[10px] tracking-[1.5px] text-blue-100/70 uppercase">University career services portal</div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <span className={`pill ${approved ? 'pill-green' : 'pill-amber'}`}>
              {approved ? 'Admin approved' : 'Pending admin approval'}
            </span>
            <button className="secondary-btn" onClick={refresh}><RefreshCw size={13} /> Refresh</button>
            <button className="secondary-btn" onClick={logout}><LogOut size={13} /> Sign out</button>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-5 py-6 space-y-5">
        {university && (
          <section className="panel">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="company-logo">{university.logo_text || 'UN'}</div>
                <div>
                  <h2 className="font-display text-xl font-extrabold">{university.name}</h2>
                  <p className="text-xs text-slate-500 mt-1">{university.location} · {university.website}</p>
                  <p className="text-[11px] text-slate-500 leading-5 mt-2 max-w-3xl">{university.description}</p>
                </div>
              </div>
              <a className="secondary-btn" href="/" target="_blank" rel="noreferrer">
                Student workspace <ExternalLink size={12} />
              </a>
            </div>
            {!approved && (
              <div className="rounded-xl bg-amber-50 border border-amber-100 p-4 mt-4">
                <div className="flex items-center gap-2 text-amber-800 font-extrabold text-xs">
                  <Clock3 size={15} /> Waiting for InternIQ BD admin verification
                </div>
                <p className="text-[11px] text-amber-800/80 leading-5 mt-2">
                  Your account is registered. An admin must approve the university before you can review
                  student verification requests, publish career services, submit campus listings or create
                  campus programs. Use Refresh after approval.
                </p>
              </div>
            )}
          </section>
        )}

        <div className="stat-grid">
          {[
            { label: 'Verified students', value: metrics.verified_students ?? 0, icon: Users, bg: '#e6f8ef', color: '#27966a' },
            { label: 'Pending verifications', value: metrics.pending_verifications ?? 0, icon: Clock3, bg: '#fff2df', color: '#bd7d26' },
            { label: 'Published services', value: metrics.published_services ?? 0, icon: BriefcaseBusiness, bg: '#eaf0ff', color: '#526be4' },
            { label: 'Open campus listings', value: metrics.open_campus_listings ?? 0, icon: Building2, bg: '#f1eaff', color: '#8c64ca' },
          ].map((item) => (
            <div className="stat-card" key={item.label}>
              <div className="stat-icon" style={{ background: item.bg, color: item.color }}><item.icon size={18} /></div>
              <div><div className="stat-value">{item.value}</div><div className="stat-label">{item.label}</div></div>
            </div>
          ))}
        </div>

        {approved && (
          <>
            <div className="flex flex-wrap gap-2">
              {tabs.map((tab) => (
                <button key={tab.id}
                        className={`pill px-4 py-2.5 ${activeTab === tab.id ? 'pill-blue' : 'pill-gray'}`}
                        onClick={() => setActiveTab(tab.id)}>
                  <tab.icon size={13} /> {tab.label} · {tab.count}
                </button>
              ))}
            </div>

            {activeTab === 'verifications' && (
              <section className="panel">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="tag">STUDENT VERIFICATION QUEUE</div>
                    <h3 className="font-display text-base font-extrabold mt-1">Review affiliation requests</h3>
                    <p className="text-xs text-slate-500 mt-1">
                      Approving sets the student&apos;s profile university and unlocks career services,
                      campus listings and programs for them.
                    </p>
                  </div>
                  <select className="field !w-auto" value={verificationFilter}
                          onChange={(event) => setVerificationFilter(event.target.value)}>
                    <option value="all">All requests</option>
                    <option value="pending">Pending</option>
                    <option value="verified">Verified</option>
                    <option value="rejected">Rejected</option>
                  </select>
                </div>
                <div className="space-y-3 mt-4">
                  {filteredVerifications.map((row) => (
                    <article key={row.id} className="rounded-xl border border-slate-100 p-4">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-extrabold">{row.student_name}</span>
                            <span className={`pill ${row.status === 'verified' ? 'pill-green' : row.status === 'pending' ? 'pill-amber' : 'pill-gray'}`}>
                              {row.status}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500 mt-1">{row.student_email}</div>
                          <div className="grid sm:grid-cols-3 gap-2 mt-3 text-[11px] text-slate-600">
                            <div><span className="text-slate-400">Student ID:</span> <b>{row.student_identifier}</b></div>
                            <div><span className="text-slate-400">Department:</span> <b>{row.department || 'Not specified'}</b></div>
                            <div><span className="text-slate-400">Graduation:</span> <b>{row.graduation_year || 'Not specified'}</b></div>
                          </div>
                          {row.note && <p className="text-[11px] text-slate-500 leading-5 mt-2">Student note: {row.note}</p>}
                          {row.review_reason && (
                            <p className="text-[11px] text-slate-500 leading-5 mt-2">
                              Reviewer note: {row.review_reason} · {formatDate(row.reviewed_at)}
                            </p>
                          )}
                        </div>
                        {row.status === 'pending' && (
                          <div className="flex gap-2">
                            <button className="secondary-btn text-rose-600" disabled={busy === `verification-${row.id}`}
                                    onClick={() => decideVerification(row, 'rejected')}>
                              <XCircle size={13} /> Reject
                            </button>
                            <button className="primary-btn" disabled={busy === `verification-${row.id}`}
                                    onClick={() => decideVerification(row, 'verified')}>
                              <CheckCircle2 size={13} /> Approve
                            </button>
                          </div>
                        )}
                      </div>
                    </article>
                  ))}
                  {!filteredVerifications.length && <div className="empty">No verification requests in this view.</div>}
                </div>
              </section>
            )}

            {activeTab === 'services' && (
              <div className="grid lg:grid-cols-[.95fr_1.05fr] gap-4">
                <section className="panel">
                  <div className="tag">NEW CAREER SERVICE</div>
                  <h3 className="font-display text-base font-extrabold mt-1">Add a workshop, event or resource</h3>
                  <form onSubmit={createService} className="space-y-3 mt-4">
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Title</label>
                      <input className="field" value={serviceForm.title} required minLength={3} maxLength={220}
                             onChange={(event) => setServiceForm({ ...serviceForm, title: event.target.value })} />
                    </div>
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Type</label>
                        <select className="field" value={serviceForm.service_type}
                                onChange={(event) => setServiceForm({ ...serviceForm, service_type: event.target.value })}>
                          <option value="workshop">Workshop</option>
                          <option value="advising">Advising</option>
                          <option value="resource">Resource</option>
                          <option value="event">Event</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Location (optional)</label>
                        <input className="field" value={serviceForm.location} maxLength={180}
                               onChange={(event) => setServiceForm({ ...serviceForm, location: event.target.value })} />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Description</label>
                      <textarea className="field h-24 py-2" value={serviceForm.description} required minLength={10} maxLength={10000}
                                onChange={(event) => setServiceForm({ ...serviceForm, description: event.target.value })} />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">HTTPS link (optional)</label>
                      <input className="field" value={serviceForm.url} maxLength={700} placeholder="https://..."
                             onChange={(event) => setServiceForm({ ...serviceForm, url: event.target.value })} />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Scheduled date/time (optional)</label>
                      <input className="field" type="datetime-local" value={serviceForm.scheduled_at}
                             onChange={(event) => setServiceForm({ ...serviceForm, scheduled_at: event.target.value })} />
                    </div>
                    <label className="flex items-center gap-2 text-[11px] font-bold text-slate-600">
                      <input type="checkbox" checked={serviceForm.is_published}
                             onChange={(event) => setServiceForm({ ...serviceForm, is_published: event.target.checked })} />
                      Publish immediately to verified students
                    </label>
                    <button className="primary-btn" disabled={Boolean(busy)}>
                      <Plus size={13} /> {busy === 'service-create' ? 'Saving...' : 'Save career service'}
                    </button>
                  </form>
                </section>
                <section className="panel">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="tag">PUBLISHED &amp; DRAFT SERVICES</div>
                      <h3 className="font-display text-base font-extrabold mt-1">Career services</h3>
                    </div>
                    <span className="pill pill-blue">{services.length}</span>
                  </div>
                  <div className="space-y-3 mt-4">
                    {services.map((row) => (
                      <article key={row.id} className="rounded-xl border border-slate-100 p-3">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap gap-2">
                              <span className="pill pill-blue">{serviceLabels[row.service_type] || row.service_type}</span>
                              <span className={`pill ${row.is_published ? 'pill-green' : 'pill-gray'}`}>
                                {row.is_published ? 'Published' : 'Draft'}
                              </span>
                            </div>
                            <div className="text-xs font-extrabold mt-2">{row.title}</div>
                            <p className="text-[11px] text-slate-500 leading-5 mt-1">{row.description}</p>
                            <div className="flex flex-wrap gap-2 mt-2 text-[10px] text-slate-400">
                              {row.location && <span>{row.location}</span>}
                              {row.scheduled_at && <span>{formatDate(row.scheduled_at)}</span>}
                              {row.url && <a className="text-indigo-600 font-bold" href={row.url} target="_blank" rel="noreferrer">Open link</a>}
                            </div>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <button className="secondary-btn" onClick={() => toggleServicePublish(row)} disabled={Boolean(busy)}>
                              {row.is_published ? 'Unpublish' : 'Publish'}
                            </button>
                            <button className="secondary-btn" onClick={() => editService(row)} disabled={Boolean(busy)}>Edit</button>
                            <button className="secondary-btn text-rose-600" onClick={() => deleteService(row)} disabled={Boolean(busy)}>
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </div>
                      </article>
                    ))}
                    {!services.length && <div className="empty">No career services yet.</div>}
                  </div>
                </section>
              </div>
            )}

            {activeTab === 'listings' && (
              <div className="grid lg:grid-cols-[.95fr_1.05fr] gap-4">
                <section className="panel">
                  <div className="tag">NEW CAMPUS-ONLY LISTING</div>
                  <h3 className="font-display text-base font-extrabold mt-1">Submit an internship for admin review</h3>
                  <p className="text-[11px] text-slate-500 leading-5 mt-1">
                    Campus listings are visible only to verified students of your university, and only after
                    an InternIQ BD admin verifies the listing. The partner company must already be verified.
                  </p>
                  <form onSubmit={createListing} className="space-y-3 mt-4">
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Verified partner company</label>
                      <select className="field" value={listingForm.company_id} required
                              onChange={(event) => setListingForm({ ...listingForm, company_id: event.target.value })}>
                        <option value="">Select a verified company</option>
                        {companies.map((company) => (
                          <option key={company.id} value={company.id}>{company.name}</option>
                        ))}
                      </select>
                      {!companies.length && <p className="text-[10px] text-amber-700 mt-1">No verified companies are available yet.</p>}
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Title</label>
                      <input className="field" value={listingForm.title} required minLength={3} maxLength={220}
                             onChange={(event) => setListingForm({ ...listingForm, title: event.target.value })} />
                    </div>
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Category</label>
                        <input className="field" value={listingForm.category} required
                               onChange={(event) => setListingForm({ ...listingForm, category: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Location</label>
                        <input className="field" value={listingForm.location}
                               onChange={(event) => setListingForm({ ...listingForm, location: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Work mode</label>
                        <input className="field" value={listingForm.work_mode}
                               onChange={(event) => setListingForm({ ...listingForm, work_mode: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Stipend</label>
                        <input className="field" value={listingForm.stipend}
                               onChange={(event) => setListingForm({ ...listingForm, stipend: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Duration</label>
                        <input className="field" value={listingForm.duration}
                               onChange={(event) => setListingForm({ ...listingForm, duration: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Deadline (display text)</label>
                        <input className="field" value={listingForm.deadline} required minLength={3}
                               onChange={(event) => setListingForm({ ...listingForm, deadline: event.target.value })} />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Description (30+ characters)</label>
                      <textarea className="field h-24 py-2" value={listingForm.description} required minLength={30} maxLength={20000}
                                onChange={(event) => setListingForm({ ...listingForm, description: event.target.value })} />
                    </div>
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Skills (comma separated)</label>
                        <input className="field" value={listingForm.skills} placeholder="Python, SQL, Communication"
                               onChange={(event) => setListingForm({ ...listingForm, skills: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Auto-expiry (optional)</label>
                        <input className="field" type="datetime-local" value={listingForm.expires_at}
                               onChange={(event) => setListingForm({ ...listingForm, expires_at: event.target.value })} />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Source URL (optional)</label>
                      <input className="field" value={listingForm.source_url} maxLength={700} placeholder="https://..."
                             onChange={(event) => setListingForm({ ...listingForm, source_url: event.target.value })} />
                    </div>
                    <button className="primary-btn" disabled={Boolean(busy) || !companies.length}>
                      <Send size={13} /> {busy === 'listing-create' ? 'Submitting...' : 'Submit campus listing'}
                    </button>
                  </form>
                </section>
                <section className="panel">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="tag">CAMPUS LISTINGS</div>
                      <h3 className="font-display text-base font-extrabold mt-1">University-only opportunities</h3>
                    </div>
                    <span className="pill pill-green">{listings.length}</span>
                  </div>
                  <div className="space-y-3 mt-4">
                    {listings.map((row) => (
                      <article key={row.id} className="rounded-xl border border-slate-100 p-3">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <div className="flex flex-wrap gap-2">
                              <span className={`pill ${row.verification_status === 'verified' ? 'pill-green' : row.verification_status === 'pending' ? 'pill-amber' : 'pill-gray'}`}>
                                Admin: {row.verification_status}
                              </span>
                              <span className={`pill ${row.status === 'open' ? 'pill-blue' : 'pill-gray'}`}>{row.status}</span>
                            </div>
                            <div className="text-xs font-extrabold mt-2">{row.title}</div>
                            <div className="text-[10px] text-slate-500 mt-1">
                              {row.company?.name} · {row.work_mode} · {row.location}
                            </div>
                            <p className="text-[11px] text-slate-500 leading-5 mt-2">{row.description}</p>
                            {row.moderation_reason && (
                              <p className="text-[11px] text-rose-600 mt-2">Moderation note: {row.moderation_reason}</p>
                            )}
                          </div>
                          <div className="w-full sm:w-auto flex flex-wrap gap-2">
                            <button className="secondary-btn" onClick={() => editListing(row)} disabled={Boolean(busy)}>Edit</button>
                            {row.status !== 'closed' && (
                              <button className="secondary-btn" onClick={() => updateListingStatus(row, 'closed')} disabled={Boolean(busy)}>Close</button>
                            )}
                            {row.status !== 'open' && (
                              <button className="secondary-btn" onClick={() => updateListingStatus(row, 'open')} disabled={Boolean(busy)}>Reopen</button>
                            )}
                            {row.status !== 'archived' && (
                              <button className="secondary-btn" onClick={() => updateListingStatus(row, 'archived')} disabled={Boolean(busy)}>Archive</button>
                            )}
                          </div>
                        </div>
                      </article>
                    ))}
                    {!listings.length && <div className="empty">No campus-only listings yet.</div>}
                  </div>
                </section>
              </div>
            )}

            {activeTab === 'programs' && (
              <div className="grid lg:grid-cols-[.95fr_1.05fr] gap-4">
                <section className="panel">
                  <div className="tag">NEW CAMPUS PROGRAM</div>
                  <h3 className="font-display text-base font-extrabold mt-1">Career fair, drive or campus event</h3>
                  <form onSubmit={createProgram} className="space-y-3 mt-4">
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Title</label>
                      <input className="field" value={programForm.title} required minLength={3} maxLength={220}
                             onChange={(event) => setProgramForm({ ...programForm, title: event.target.value })} />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Description (20+ characters)</label>
                      <textarea className="field h-24 py-2" value={programForm.description} required minLength={20} maxLength={10000}
                                onChange={(event) => setProgramForm({ ...programForm, description: event.target.value })} />
                    </div>
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Program type</label>
                        <select className="field" value={programForm.program_type}
                                onChange={(event) => setProgramForm({ ...programForm, program_type: event.target.value })}>
                          <option value="career_fair">Career fair</option>
                          <option value="recruitment_drive">Recruitment drive</option>
                          <option value="hackathon">Hackathon</option>
                          <option value="mentorship">Mentorship</option>
                          <option value="workshop">Workshop</option>
                          <option value="other">Other</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Initial status</label>
                        <select className="field" value={programForm.status}
                                onChange={(event) => setProgramForm({ ...programForm, status: event.target.value })}>
                          <option value="draft">Draft</option>
                          <option value="published">Published</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Starts at</label>
                        <input className="field" type="datetime-local" value={programForm.starts_at} required
                               onChange={(event) => setProgramForm({ ...programForm, starts_at: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Ends at (optional)</label>
                        <input className="field" type="datetime-local" value={programForm.ends_at}
                               onChange={(event) => setProgramForm({ ...programForm, ends_at: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Location</label>
                        <input className="field" value={programForm.location}
                               onChange={(event) => setProgramForm({ ...programForm, location: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Mode</label>
                        <input className="field" value={programForm.mode}
                               onChange={(event) => setProgramForm({ ...programForm, mode: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Capacity (optional)</label>
                        <input className="field" type="number" min={1} max={10000} value={programForm.capacity}
                               onChange={(event) => setProgramForm({ ...programForm, capacity: event.target.value })} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-600 mb-1">Focus skills (comma separated)</label>
                        <input className="field" value={programForm.skills} placeholder="Python, Communication"
                               onChange={(event) => setProgramForm({ ...programForm, skills: event.target.value })} />
                      </div>
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Partner company (optional, verified)</label>
                      <select className="field" value={programForm.company_id}
                              onChange={(event) => setProgramForm({ ...programForm, company_id: event.target.value })}>
                        <option value="">No partner company</option>
                        {companies.map((company) => (
                          <option key={company.id} value={company.id}>{company.name}</option>
                        ))}
                      </select>
                    </div>
                    <button className="primary-btn" disabled={Boolean(busy)}>
                      <Plus size={13} /> {busy === 'program-create' ? 'Saving...' : 'Save campus program'}
                    </button>
                  </form>
                </section>
                <section className="panel">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="tag">CAMPUS RECRUITMENT PROGRAMS</div>
                      <h3 className="font-display text-base font-extrabold mt-1">Programs &amp; registration rosters</h3>
                    </div>
                    <span className="pill pill-blue">{programs.length}</span>
                  </div>
                  <div className="space-y-3 mt-4">
                    {programs.map((row) => {
                      const full = row.capacity !== null && row.capacity !== undefined && row.registered_count >= row.capacity;
                      return (
                        <article key={row.id} className="rounded-xl border border-slate-100 p-3">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="flex flex-wrap gap-2">
                                <span className="pill pill-blue">{programLabels[row.program_type] || row.program_type}</span>
                                <span className={`pill ${row.status === 'published' ? 'pill-green' : row.status === 'draft' ? 'pill-amber' : 'pill-gray'}`}>
                                  {row.status}
                                </span>
                                {full && <span className="pill pill-gray">Full</span>}
                              </div>
                              <div className="text-xs font-extrabold mt-2">{row.title}</div>
                              <div className="flex flex-wrap gap-2 mt-1 text-[10px] text-slate-500">
                                <span className="inline-flex items-center gap-1"><CalendarDays size={11} /> {formatDate(row.starts_at)}</span>
                                <span>{row.location || row.mode}</span>
                                <span>{row.registered_count}{row.capacity !== null && row.capacity !== undefined ? ` / ${row.capacity}` : ''} registered</span>
                                {row.company_name && <span className="inline-flex items-center gap-1"><Building2 size={11} /> {row.company_name}</span>}
                              </div>
                              <p className="text-[11px] text-slate-500 leading-5 mt-2">{row.description}</p>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <button className="secondary-btn" onClick={() => editProgram(row)} disabled={Boolean(busy)}>Edit</button>
                              {row.status !== 'published' && (
                                <button className="secondary-btn" onClick={() => updateProgramStatus(row, 'published')} disabled={Boolean(busy)}>Publish</button>
                              )}
                              {row.status === 'published' && (
                                <button className="secondary-btn" onClick={() => updateProgramStatus(row, 'closed')} disabled={Boolean(busy)}>Close</button>
                              )}
                              {row.status !== 'archived' && (
                                <button className="secondary-btn" onClick={() => updateProgramStatus(row, 'archived')} disabled={Boolean(busy)}>Archive</button>
                              )}
                              <button className="primary-btn" onClick={() => toggleRoster(row.id)}>
                                <Users size={13} /> {rosterProgramId === row.id ? 'Hide roster' : 'Roster'}
                              </button>
                            </div>
                          </div>
                          {rosterProgramId === row.id && (
                            <div className="mt-3 pt-3 border-t border-slate-100">
                              <div className="text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-2">
                                Registrations ({rosterRows.length})
                              </div>
                              {rosterRows.map((item) => (
                                <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2 border-b border-slate-50 last:border-0">
                                  <div>
                                    <div className="text-[11px] font-bold">{item.student_name}</div>
                                    <div className="text-[10px] text-slate-500">
                                      {item.student_email} · {item.department || 'Department not set'}
                                      {item.graduation_year ? ` · ${item.graduation_year}` : ''}
                                    </div>
                                  </div>
                                  <span className={`pill ${item.status === 'registered' ? 'pill-green' : 'pill-gray'}`}>{item.status}</span>
                                </div>
                              ))}
                              {!rosterRows.length && <div className="empty">No registrations yet.</div>}
                            </div>
                          )}
                        </article>
                      );
                    })}
                    {!programs.length && <div className="empty">No campus programs yet.</div>}
                  </div>
                </section>
              </div>
            )}

            <div className="panel bg-slate-50">
              <div className="flex flex-wrap items-start gap-3 text-[11px] text-slate-500 leading-5">
                <Sparkles size={15} className="text-indigo-500 mt-0.5" />
                <p>
                  Campus-only listings still require InternIQ BD admin verification before students can see or
                  apply to them. Content changes reset listing verification to pending. Student verification is a
                  career-services attestation based on the submitted identifier and details; no documents are uploaded.
                </p>
              </div>
            </div>
          </>
        )}
      </main>
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}
