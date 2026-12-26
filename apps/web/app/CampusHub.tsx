'use client';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  BriefcaseBusiness,
  Building2,
  CalendarDays,
  CheckCircle2,
  Clock3,
  ExternalLink,
  GraduationCap,
  MapPin,
  Send,
  XCircle,
} from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
type Notify = (message: string) => void;

function errorText(payload: any, fallback: string): string {
  const detail = payload?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((row: any) => row?.msg || JSON.stringify(row)).join('; ') || fallback;
  }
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
  if (!response.ok) throw new Error(errorText(data, `Request failed (${response.status})`));
  return data;
}

function formatDate(value?: string | null): string {
  if (!value) return 'Schedule not published';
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

export default function CampusHub({ token, notify }: { token: string; notify: Notify }) {
  const [overview, setOverview] = useState<any>(null);
  const [universities, setUniversities] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [form, setForm] = useState({
    university_id: '', student_identifier: '', department: '', graduation_year: '', note: '',
  });

  const load = useCallback(async () => {
    try {
      const [ov, unis] = await Promise.all([
        request('/campus/overview', token),
        fetch(`${API}/universities`).then((response) => response.json()),
      ]);
      setOverview(ov);
      setUniversities(Array.isArray(unis) ? unis : []);
      const verification = ov?.verification;
      if (verification) {
        setForm({
          university_id: verification.university_id || '',
          student_identifier: verification.student_identifier || '',
          department: verification.department || '',
          graduation_year: verification.graduation_year ? String(verification.graduation_year) : '',
          note: verification.note || '',
        });
      }
    } catch (error: any) {
      notify(error?.message || 'Could not load campus data.');
    } finally {
      setLoading(false);
    }
  }, [token, notify]);

  useEffect(() => { load(); }, [load]);

  const submitVerification = async (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    if (!form.university_id) {
      notify('Select an approved university first.');
      return;
    }
    setBusy('verification');
    try {
      await request('/students/me/university-verification', token, {
        method: 'POST',
        body: JSON.stringify({
          university_id: form.university_id,
          student_identifier: form.student_identifier.trim(),
          department: form.department.trim(),
          graduation_year: form.graduation_year ? Number(form.graduation_year) : null,
          note: form.note.trim(),
        }),
      });
      await load();
      notify('Verification request sent to the university career services office.');
    } catch (error: any) {
      notify(error?.message || 'Could not submit verification request.');
    } finally {
      setBusy('');
    }
  };

  const saveListing = async (listingId: string, status: 'saved' | 'applied') => {
    if (busy) return;
    setBusy(`${status}-${listingId}`);
    try {
      await request('/applications', token, {
        method: 'POST',
        body: JSON.stringify({ internship_id: listingId, status }),
      });
      notify(status === 'applied'
        ? 'Application marked as applied in your tracker.'
        : 'Campus listing saved to your application tracker.');
    } catch (error: any) {
      notify(error?.message || 'Could not update the application tracker.');
    } finally {
      setBusy('');
    }
  };

  const registerProgram = async (programId: string) => {
    if (busy) return;
    setBusy(`program-${programId}`);
    try {
      await request(`/campus/programs/${programId}/register`, token, { method: 'POST' });
      await load();
      notify('Registered for the campus program.');
    } catch (error: any) {
      notify(error?.message || 'Could not register for the program.');
    } finally {
      setBusy('');
    }
  };

  const cancelProgram = async (programId: string) => {
    if (busy) return;
    setBusy(`program-${programId}`);
    try {
      await request(`/campus/programs/${programId}/register`, token, { method: 'DELETE' });
      await load();
      notify('Campus program registration cancelled.');
    } catch (error: any) {
      notify(error?.message || 'Could not cancel the program registration.');
    } finally {
      setBusy('');
    }
  };

  if (loading) {
    return <div className="panel empty">Loading your campus association...</div>;
  }

  const verification = overview?.verification;
  const verified = Boolean(overview?.is_verified);
  const university = overview?.verified_university;

  return (
    <div className="space-y-4">
      <section className="panel bg-gradient-to-r from-[#eef3ff] to-white">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="h-11 w-11 rounded-2xl bg-indigo-100 text-indigo-600 grid place-items-center flex-none">
              <GraduationCap size={22} />
            </div>
            <div>
              <div className="tag">CAMPUS &amp; UNIVERSITY</div>
              <h3 className="font-display text-lg font-extrabold mt-1">Your university career hub</h3>
              <p className="text-xs text-slate-500 mt-1 max-w-2xl">
                Verify your student affiliation to unlock career services, campus-only internships and
                recruitment programs shared by your university career services office.
              </p>
            </div>
          </div>
          <span className={`pill ${verified ? 'pill-green' : verification?.status === 'pending' ? 'pill-amber' : 'pill-gray'}`}>
            {verified ? 'Verified student' : verification?.status === 'pending' ? 'Verification pending' : 'Not verified'}
          </span>
        </div>
      </section>

      {verified && university ? (
        <>
          <section className="panel">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="tag">VERIFIED AFFILIATION</div>
                <h3 className="font-display text-lg font-extrabold mt-1">{university.name}</h3>
                <div className="flex flex-wrap gap-3 mt-2 text-[11px] text-slate-500">
                  <span className="inline-flex items-center gap-1"><MapPin size={12} /> {university.location}</span>
                  {university.website && (
                    <a className="text-indigo-600 font-bold inline-flex items-center gap-1" href={university.website} target="_blank" rel="noreferrer">
                      University website <ExternalLink size={11} />
                    </a>
                  )}
                </div>
              </div>
              <span className="pill pill-green"><CheckCircle2 size={12} /> Career services verified</span>
            </div>
            {verification && (
              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 mt-4 text-[11px]">
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[9px] uppercase tracking-wider text-slate-400 font-bold">Student ID</div>
                  <div className="font-bold mt-1">{verification.student_identifier}</div>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[9px] uppercase tracking-wider text-slate-400 font-bold">Department</div>
                  <div className="font-bold mt-1">{verification.department || 'Not specified'}</div>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[9px] uppercase tracking-wider text-slate-400 font-bold">Graduation year</div>
                  <div className="font-bold mt-1">{verification.graduation_year || 'Not specified'}</div>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  <div className="text-[9px] uppercase tracking-wider text-slate-400 font-bold">Verified on</div>
                  <div className="font-bold mt-1">{formatDate(verification.reviewed_at)}</div>
                </div>
              </div>
            )}
          </section>

          <div className="grid lg:grid-cols-2 gap-4">
            <section className="panel">
              <div className="flex items-center justify-between">
                <div>
                  <div className="tag">CAREER SERVICES</div>
                  <h3 className="font-display font-extrabold mt-1">Workshops, advising &amp; resources</h3>
                </div>
                <span className="pill pill-blue">{overview.career_services?.length || 0}</span>
              </div>
              <div className="space-y-3 mt-4">
                {(overview.career_services || []).map((service: any) => (
                  <article key={service.id} className="rounded-xl border border-slate-100 p-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="pill pill-blue">{serviceLabels[service.service_type] || service.service_type}</span>
                      {service.scheduled_at && <span className="text-[10px] text-slate-500">{formatDate(service.scheduled_at)}</span>}
                    </div>
                    <div className="text-xs font-extrabold mt-2">{service.title}</div>
                    <p className="text-[11px] text-slate-500 leading-5 mt-1">{service.description}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 mt-2 text-[10px] text-slate-500">
                      <span>{service.location || 'Location shared by career services'}</span>
                      {service.url && (
                        <a className="text-indigo-600 font-extrabold inline-flex items-center gap-1" href={service.url} target="_blank" rel="noreferrer">
                          Open resource <ExternalLink size={11} />
                        </a>
                      )}
                    </div>
                  </article>
                ))}
                {!(overview.career_services || []).length && (
                  <div className="empty">Your university has not published career services yet.</div>
                )}
              </div>
            </section>

            <section className="panel">
              <div className="flex items-center justify-between">
                <div>
                  <div className="tag">CAMPUS INTERNSHIPS</div>
                  <h3 className="font-display font-extrabold mt-1">University-only opportunities</h3>
                </div>
                <span className="pill pill-green">{overview.listings?.length || 0}</span>
              </div>
              <div className="space-y-3 mt-4">
                {(overview.listings || []).map((listing: any) => (
                  <article key={listing.id} className="rounded-xl border border-slate-100 p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-extrabold">{listing.title}</div>
                        <div className="text-[10px] text-slate-500 mt-1">
                          {listing.company?.name} · {listing.work_mode} · {listing.location}
                        </div>
                      </div>
                      <span className="pill pill-blue">Campus only</span>
                    </div>
                    <p className="text-[11px] text-slate-500 leading-5 mt-2">{listing.description}</p>
                    <div className="flex flex-wrap gap-1 mt-2">
                      {(listing.skills || []).slice(0, 6).map((skill: string) => (
                        <span key={skill} className="pill pill-gray">{skill}</span>
                      ))}
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 mt-3">
                      <span className="text-[10px] text-slate-400">Deadline: {listing.deadline}</span>
                      <div className="flex gap-2">
                        <button
                          className="secondary-btn"
                          disabled={Boolean(busy)}
                          onClick={() => saveListing(listing.id, 'saved')}
                        >
                          Save
                        </button>
                        <button
                          className="primary-btn"
                          disabled={Boolean(busy)}
                          onClick={() => saveListing(listing.id, 'applied')}
                        >
                          {busy === `applied-${listing.id}` ? 'Saving...' : 'Apply now'}
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
                {!(overview.listings || []).length && (
                  <div className="empty">No verified campus internships are open right now.</div>
                )}
              </div>
            </section>
          </div>

          <section className="panel">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="tag">CAMPUS RECRUITMENT PROGRAMS</div>
                <h3 className="font-display font-extrabold mt-1">Fairs, drives and campus events</h3>
              </div>
              <span className="pill pill-amber">{overview.programs?.length || 0} open</span>
            </div>
            <div className="grid md:grid-cols-2 gap-3 mt-4">
              {(overview.programs || []).map((program: any) => {
                const registered = program.my_registration_status === 'registered';
                const full = program.capacity !== null && program.capacity !== undefined
                  && program.registered_count >= program.capacity && !registered;
                return (
                  <article key={program.id} className="rounded-xl border border-slate-100 p-4 flex flex-col gap-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap gap-2">
                          <span className="pill pill-blue">{programLabels[program.program_type] || program.program_type}</span>
                          {program.my_registration_status && (
                            <span className={`pill ${registered ? 'pill-green' : 'pill-gray'}`}>
                              {registered ? 'Registered' : 'Cancelled'}
                            </span>
                          )}
                        </div>
                        <div className="text-sm font-extrabold mt-2">{program.title}</div>
                      </div>
                      {program.company_name && (
                        <span className="pill pill-gray"><Building2 size={11} /> {program.company_name}</span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-500 leading-5">{program.description}</p>
                    <div className="grid sm:grid-cols-2 gap-2 text-[10px] text-slate-500">
                      <span className="inline-flex items-center gap-1"><CalendarDays size={12} /> {formatDate(program.starts_at)}</span>
                      <span className="inline-flex items-center gap-1"><MapPin size={12} /> {program.location || program.mode}</span>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {(program.skills || []).map((skill: string) => (
                        <span key={skill} className="pill pill-gray">{skill}</span>
                      ))}
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 mt-auto pt-3 border-t border-slate-100">
                      <span className="text-[10px] text-slate-500">
                        {program.registered_count} registered
                        {program.capacity !== null && program.capacity !== undefined ? ` / ${program.capacity} seats` : ' · open capacity'}
                      </span>
                      {registered ? (
                        <button className="secondary-btn" disabled={Boolean(busy)} onClick={() => cancelProgram(program.id)}>
                          {busy === `program-${program.id}` ? 'Working...' : 'Cancel registration'}
                        </button>
                      ) : (
                        <button
                          className="primary-btn"
                          disabled={Boolean(busy) || full}
                          onClick={() => registerProgram(program.id)}
                        >
                          <Send size={12} /> {full ? 'Program full' : busy === `program-${program.id}` ? 'Registering...' : 'Register'}
                        </button>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
            {!(overview.programs || []).length && (
              <div className="empty mt-4">No published campus programs right now. Check back soon.</div>
            )}
          </section>
        </>
      ) : (
        <div className="grid lg:grid-cols-[1.05fr_.95fr] gap-4">
          <section className="panel">
            <div className="tag">STUDENT VERIFICATION</div>
            <h3 className="font-display font-extrabold text-base mt-1">
              {verification?.status === 'pending' ? 'Your request is with the university' : 'Verify your student affiliation'}
            </h3>
            {verification?.status === 'pending' ? (
              <div className="rounded-xl bg-amber-50 border border-amber-100 p-4 mt-4">
                <div className="flex items-center gap-2 text-amber-800 font-extrabold text-xs">
                  <Clock3 size={15} /> Pending review at {verification.university_name}
                </div>
                <p className="text-[11px] text-amber-800/80 leading-5 mt-2">
                  Submitted student ID: <b>{verification.student_identifier}</b>
                  {verification.department ? ` · ${verification.department}` : ''}
                  {verification.graduation_year ? ` · Class of ${verification.graduation_year}` : ''}.
                  The university career services office will approve or reject your request. Campus content appears here once approved.
                </p>
              </div>
            ) : (
              <>
                {verification?.status === 'rejected' && (
                  <div className="rounded-xl bg-rose-50 border border-rose-100 p-4 mt-4">
                    <div className="flex items-center gap-2 text-rose-700 font-extrabold text-xs">
                      <XCircle size={15} /> Previous request rejected by {verification.university_name}
                    </div>
                    <p className="text-[11px] text-rose-700/80 leading-5 mt-2">
                      {verification.review_reason || 'No reason was provided.'} You can correct your details and resubmit below.
                    </p>
                  </div>
                )}
                <form onSubmit={submitVerification} className="space-y-3 mt-4">
                  <div>
                    <label className="block text-[10px] font-bold text-slate-600 mb-1">Approved university</label>
                    <select
                      className="field"
                      value={form.university_id}
                      onChange={(event) => setForm({ ...form, university_id: event.target.value })}
                      required
                    >
                      <option value="">Select your university</option>
                      {universities.map((item: any) => (
                        <option key={item.id} value={item.id}>{item.name}</option>
                      ))}
                    </select>
                    {!universities.length && (
                      <p className="text-[10px] text-slate-400 mt-1">No approved universities are listed yet.</p>
                    )}
                  </div>
                  <div className="grid sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Student / roll identifier</label>
                      <input
                        className="field"
                        value={form.student_identifier}
                        onChange={(event) => setForm({ ...form, student_identifier: event.target.value })}
                        minLength={3}
                        maxLength={80}
                        placeholder="e.g. CSE-2023-018"
                        required
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-bold text-slate-600 mb-1">Department</label>
                      <input
                        className="field"
                        value={form.department}
                        onChange={(event) => setForm({ ...form, department: event.target.value })}
                        maxLength={100}
                        placeholder="e.g. Computer Science & Engineering"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-600 mb-1">Graduation year</label>
                    <input
                      className="field"
                      type="number"
                      min={1990}
                      max={2100}
                      value={form.graduation_year}
                      onChange={(event) => setForm({ ...form, graduation_year: event.target.value })}
                      placeholder="e.g. 2027"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-slate-600 mb-1">Note to the university (optional)</label>
                    <textarea
                      className="field h-24 py-2"
                      value={form.note}
                      onChange={(event) => setForm({ ...form, note: event.target.value })}
                      maxLength={1000}
                      placeholder="Anything the career services office should know when reviewing your request."
                    />
                  </div>
                  <button className="primary-btn" disabled={Boolean(busy) || !universities.length}>
                    <Send size={13} /> {busy === 'verification' ? 'Submitting...' : 'Submit verification request'}
                  </button>
                </form>
              </>
            )}
          </section>

          <section className="panel">
            <div className="tag">HOW CAMPUS ACCESS WORKS</div>
            <h3 className="font-display font-extrabold text-base mt-1">Verified by your university</h3>
            <div className="space-y-3 mt-4 text-[11px] text-slate-600 leading-5">
              <div className="flex gap-3">
                <span className="h-7 w-7 rounded-lg bg-indigo-50 text-indigo-600 grid place-items-center flex-none"><BriefcaseBusiness size={14} /></span>
                <p><b>Campus-only internships.</b> University-specific listings are reviewed by the InternIQ BD admin team and are only visible to verified students of that university.</p>
              </div>
              <div className="flex gap-3">
                <span className="h-7 w-7 rounded-lg bg-emerald-50 text-emerald-600 grid place-items-center flex-none"><CalendarDays size={14} /></span>
                <p><b>Career services and programs.</b> Workshops, advising sessions, career fairs and recruitment drives are published by your university career services office.</p>
              </div>
              <div className="flex gap-3">
                <span className="h-7 w-7 rounded-lg bg-amber-50 text-amber-600 grid place-items-center flex-none"><GraduationCap size={14} /></span>
                <p><b>One active affiliation.</b> You can hold one pending or verified university affiliation at a time. If a request is rejected, update your details and resubmit it.</p>
              </div>
            </div>
            <div className="rounded-xl bg-slate-50 border border-slate-100 p-3 mt-4 text-[10px] leading-5 text-slate-500">
              {overview?.disclaimer || 'University affiliation is verified by the university career services office. Campus content is visible only to verified students.'}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
