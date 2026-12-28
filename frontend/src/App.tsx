import { useCallback, useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useNavigate, useParams } from 'react-router-dom';
import { api } from './api';
import type { Election, Receipt, Results, Role, User } from './types';

interface Session { token: string; user: User }
interface AiReport { summary: string; source: 'local_fallback' | 'openai_compatible'; model: string }

const date = (value: string) => new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
const statusText: Record<Election['status'], string> = {
  DRAFT: 'Черновик', SCHEDULED: 'Запланировано', ACTIVE: 'Активно', CLOSED: 'Закрыто', PUBLISHED: 'Опубликовано', CANCELLED: 'Отменено',
};

function Message({ error }: { error: unknown }) {
  return error ? <div className="alert error" role="alert">{error instanceof Error ? error.message : String(error)}</div> : null;
}

function Layout({ session, onLogout, children }: { session: Session | null; onLogout: () => void; children: ReactNode }) {
  return <>
    <header className="topbar">
      <Link className="brand" to="/">Transparent Vote</Link>
      <nav aria-label="Основная навигация">
        <NavLink to="/elections">Голосования</NavLink>
        <NavLink to="/verify">Проверка</NavLink>
        {session?.user.role === 'ORGANIZER' && <NavLink to="/organizer">Организация</NavLink>}
        {session?.user.role === 'ADMIN' && <NavLink to="/admin">Пользователи</NavLink>}
      </nav>
      <div className="account">
        {session ? <><span>{session.user.display_name}</span><button className="link" onClick={onLogout}>Выйти</button></> : <Link to="/login">Войти</Link>}
      </div>
    </header>
    <main className="page">{children}</main>
  </>;
}

function Home() {
  return <section className="hero">
    <p className="eyebrow">Прозрачность и верификация</p>
    <h1>Голосование, которое можно проверить</h1>
    <p>Одноразовое право участия, обезличенные бюллетени, подписанные квитанции и независимый пересчёт опубликованного реестра.</p>
    <div className="actions"><Link className="button" to="/elections">Перейти к голосованиям</Link><Link className="button secondary" to="/verify">Проверить квитанцию</Link></div>
  </section>;
}

function Login({ onLogin }: { onLogin: (session: Session) => void }) {
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setError(null);
    const form = new FormData(event.currentTarget);
    try {
      const data = await api<{ access_token: string; user: User }>('/auth/login', { method: 'POST', body: { email: form.get('email'), password: form.get('password') } });
      onLogin({ token: data.access_token, user: data.user }); navigate('/elections');
    } catch (reason) { setError(reason); }
  };
  return <form className="card narrow" onSubmit={submit}><h1>Вход</h1><Message error={error} />
    <label>Email<input name="email" type="email" required autoComplete="email" /></label>
    <label>Пароль<input name="password" type="password" required autoComplete="current-password" /></label>
    <button className="button">Войти</button><p>Нет аккаунта? <Link to="/register">Зарегистрироваться</Link></p>
  </form>;
}

function Register() {
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setError(null);
    const form = new FormData(event.currentTarget);
    try {
      await api('/auth/register', { method: 'POST', body: { email: form.get('email'), display_name: form.get('display_name'), password: form.get('password') } });
      navigate('/login');
    } catch (reason) { setError(reason); }
  };
  return <form className="card narrow" onSubmit={submit}><h1>Регистрация</h1><Message error={error} />
    <label>Имя<input name="display_name" required maxLength={100} /></label>
    <label>Email<input name="email" type="email" required autoComplete="email" /></label>
    <label>Пароль<input name="password" type="password" minLength={12} maxLength={128} required autoComplete="new-password" /><small>Не менее 12 символов</small></label>
    <button className="button">Создать аккаунт</button>
  </form>;
}

function Elections({ session }: { session: Session | null }) {
  const [items, setItems] = useState<Election[]>([]); const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (!session) return;
    api<{ items: Election[] }>('/elections?scope=available', { token: session.token }).then(data => setItems(data.items)).catch(setError);
  }, [session]);
  if (!session) return <Navigate to="/login" />;
  return <><div className="heading"><div><p className="eyebrow">Личный кабинет</p><h1>Мои голосования</h1></div></div><Message error={error} />
    {!items.length && !error && <div className="empty">Доступных голосований пока нет.</div>}
    <div className="grid">{items.map(item => <Link className="card election" to={`/elections/${item.id}`} key={item.id}>
      <span className={`badge ${item.status.toLowerCase()}`}>{statusText[item.status]}</span><h2>{item.title}</h2><p>{item.description}</p><small>Завершение: {date(item.closes_at)}</small>
    </Link>)}</div>
  </>;
}

function downloadReceipt(receipt: Receipt) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(receipt, null, 2)], { type: 'application/json' }));
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = `receipt-${receipt.payload.ballot_id}.json`; anchor.click(); URL.revokeObjectURL(url);
}

function ElectionPage({ session }: { session: Session | null }) {
  const { id = '' } = useParams(); const [election, setElection] = useState<Election | null>(null);
  const [selected, setSelected] = useState(''); const [confirming, setConfirming] = useState(false); const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [error, setError] = useState<unknown>(null); const [busy, setBusy] = useState(false); const ballotId = useRef(crypto.randomUUID());
  useEffect(() => {
    if (!session) return;
    api<Election>(`/elections/${id}`, { token: session.token }).then(setElection).catch(setError);
  }, [id, session]);
  if (!session) return <Navigate to="/login" />;
  if (receipt) return <section className="card narrow"><div className="success-icon">✓</div><h1>Бюллетень принят</h1><p>Сохраните квитанцию: она позволит проверить включение голоса в реестр.</p>
    <dl className="hash"><dt>Номер</dt><dd>{receipt.payload.sequence}</dd><dt>Хеш бюллетеня</dt><dd>{receipt.payload.ballot_hash}</dd><dt>Ключ</dt><dd>{receipt.payload.key_id}</dd></dl>
    <button className="button" onClick={() => downloadReceipt(receipt)}>Скачать JSON</button><Link className="button secondary" to="/verify">Проверить квитанцию</Link>
  </section>;
  if (!election) return <><Message error={error} /><p>Загрузка голосования…</p></>;
  const cast = async () => {
    setBusy(true); setError(null);
    try {
      const issued = await api<{ token: string }>(`/elections/${election.id}/participation-token`, { method: 'POST', token: session.token });
      const data = await api<Receipt>(`/elections/${election.id}/ballots`, { method: 'POST', body: { ballot_id: ballotId.current, option_id: selected, token: issued.token } });
      setReceipt(data); setConfirming(false);
    } catch (reason) { setError(reason); setConfirming(false); } finally { setBusy(false); }
  };
  return <section className="card ballot"><span className={`badge ${election.status.toLowerCase()}`}>{statusText[election.status]}</span><h1>{election.title}</h1><p>{election.description}</p>
    <p className="muted">Приём до {date(election.closes_at)}</p><Message error={error} />
    {election.participation_status === 'VOTED' ? <div className="alert info">Ваше право участия уже использовано.</div> : election.status === 'ACTIVE' ? <>
      <fieldset disabled={busy}><legend>Выберите один вариант</legend>{election.options.map(option => <label className="option" key={option.id}><input type="radio" name="option" value={option.id} checked={selected === option.id} onChange={() => setSelected(option.id)} />{option.label}</label>)}</fieldset>
      <p className="warning">После отправки изменить выбор нельзя.</p><button className="button" disabled={!selected || busy} onClick={() => setConfirming(true)}>Продолжить</button>
    </> : <div className="alert info">Подача бюллетеня недоступна в текущем состоянии.</div>}
    {election.status === 'PUBLISHED' && <Link className="button secondary" to={`/public/elections/${election.id}`}>Результаты и реестр</Link>}
    {confirming && <div className="modal-backdrop"><div className="modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title"><h2 id="confirm-title">Подтвердите выбор</h2><p>Ваш выбор: <strong>{election.options.find(item => item.id === selected)?.label}</strong></p><p>Отменить действие после отправки будет невозможно.</p><div className="actions"><button className="button" disabled={busy} onClick={cast}>{busy ? 'Отправка…' : 'Подтвердить и отправить'}</button><button className="button secondary" disabled={busy} onClick={() => setConfirming(false)}>Вернуться</button></div></div></div>}
  </section>;
}

function VerifyPage() {
  const [text, setText] = useState(''); const [result, setResult] = useState<{ valid: boolean; status: string } | null>(null); const [error, setError] = useState<unknown>(null);
  const verify = async () => {
    setError(null); setResult(null);
    try { setResult(await api('/receipts/verify', { method: 'POST', body: JSON.parse(text) })); } catch (reason) { setError(reason); }
  };
  return <section className="card"><h1>Проверка квитанции</h1><p>Вставьте содержимое JSON-квитанции. Выбранный вариант для проверки не требуется.</p>
    <label>JSON-квитанция<textarea rows={12} value={text} onChange={event => setText(event.target.value)} placeholder='{"payload": …, "signature": …}' /></label>
    <button className="button" disabled={!text.trim()} onClick={verify}>Проверить</button><Message error={error} />
    {result && <div className={`alert ${result.valid ? 'success' : 'error'}`} role="status">{result.valid ? 'Квитанция действительна' : `Проверка не пройдена: ${result.status}`}</div>}
  </section>;
}

function PublicResults() {
  const { id = '' } = useParams(); const [data, setData] = useState<{ title: string; results: Results; public_key: { fingerprint: string }; checkpoint: { payload: { head_hash: string } }; options?: { id: string; label: string }[] } | null>(null); const [error, setError] = useState<unknown>(null);
  useEffect(() => { api<typeof data>(`/public/elections/${id}/results`).then(setData).catch(setError); }, [id]);
  if (!data) return <><Message error={error} /><p>Загрузка результатов…</p></>;
  const labels = new Map(data.options?.map(item => [item.id, item.label]));
  return <section><h1>{data.title}</h1><p>Опубликовано бюллетеней: {data.results.ballot_count}</p><div className="card">
    {data.results.counts.map(item => <div className="result" key={item.option_id}><div><strong>{labels.get(item.option_id) || item.option_id}</strong><span>{item.votes}</span></div><progress max={data.results.ballot_count || 1} value={item.votes} /></div>)}
    <p>Лидеры: {data.results.leaders.length ? data.results.leaders.map(item => labels.get(item) || item).join(', ') : 'нет'}</p></div>
    <div className="card"><h2>Данные для проверки</h2><dl className="hash"><dt>Head hash</dt><dd>{data.checkpoint.payload.head_hash}</dd><dt>Fingerprint</dt><dd>{data.public_key.fingerprint}</dd></dl>
      <a className="button" href={`/api/v1/public/elections/${id}/export.json`}>Скачать JSON</a><a className="button secondary" href={`/api/v1/public/elections/${id}/export.csv`}>CSV</a>
    </div>
  </section>;
}

function Organizer({ session }: { session: Session | null }) {
  const [items, setItems] = useState<Election[]>([]); const [error, setError] = useState<unknown>(null); const [showForm, setShowForm] = useState(false);
  const [reports, setReports] = useState<Record<string, AiReport>>({}); const [reportBusy, setReportBusy] = useState<string | null>(null);
  const load = useCallback(() => session && api<{ items: Election[] }>('/elections?scope=organized', { token: session.token }).then(data => setItems(data.items)).catch(setError), [session]);
  useEffect(() => { void load(); }, [load]);
  if (!session) return <Navigate to="/login" />;
  const create = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault(); setError(null); const form = new FormData(event.currentTarget);
    try {
      const election = await api<Election>('/elections', { method: 'POST', token: session.token, body: { title: form.get('title'), description: form.get('description'), opens_at: new Date(String(form.get('opens_at'))).toISOString(), closes_at: new Date(String(form.get('closes_at'))).toISOString() } });
      const options = await api<Election>(`/elections/${election.id}/options`, { method: 'PUT', token: session.token, body: { options: [{ label: form.get('option_a'), position: 1 }, { label: form.get('option_b'), position: 2 }] } });
      const userIds = String(form.get('user_ids')).split(/[\s,]+/).filter(Boolean);
      await api(`/elections/${election.id}/eligibilities`, { method: 'POST', token: session.token, body: { user_ids: userIds } });
      await api(`/elections/${election.id}/schedule`, { method: 'POST', token: session.token });
      setShowForm(false); load(); return options;
    } catch (reason) { setError(reason); }
  };
  const publish = async (id: string) => { try { await api(`/elections/${id}/publish`, { method: 'POST', token: session.token }); load(); } catch (reason) { setError(reason); } };
  const createReport = async (id: string) => {
    setReportBusy(id); setError(null);
    try {
      const report = await api<AiReport>(`/elections/${id}/ai-summary`, { method: 'POST', token: session.token });
      setReports(current => ({ ...current, [id]: report }));
    } catch (reason) { setError(reason); } finally { setReportBusy(null); }
  };
  return <><div className="heading"><h1>Панель организатора</h1><button className="button" onClick={() => setShowForm(!showForm)}>Новое голосование</button></div><Message error={error} />
    {showForm && <form className="card" onSubmit={create}><h2>Создание и планирование</h2><label>Название<input name="title" required /></label><label>Описание<textarea name="description" /></label><div className="two"><label>Открытие<input name="opens_at" type="datetime-local" required /></label><label>Закрытие<input name="closes_at" type="datetime-local" required /></label></div><div className="two"><label>Первый вариант<input name="option_a" required /></label><label>Второй вариант<input name="option_b" required /></label></div><label>UUID участников через запятую<textarea name="user_ids" required /></label><small>Участники должны быть зарегистрированы. UUID доступен администратору в списке пользователей.</small><button className="button">Создать и запланировать</button></form>}
    <div className="grid">{items.map(item => <div className="card" key={item.id}><span className={`badge ${item.status.toLowerCase()}`}>{statusText[item.status]}</span><h2>{item.title}</h2><p>Бюллетеней: {item.ballot_count}</p>{item.status === 'CLOSED' && <button className="button" onClick={() => publish(item.id)}>Опубликовать</button>}{item.status === 'PUBLISHED' && <Link to={`/public/elections/${item.id}`}>Открыть результаты</Link>}{(item.status === 'CLOSED' || item.status === 'PUBLISHED') && <button className="button secondary" disabled={reportBusy === item.id} onClick={() => createReport(item.id)}>{reportBusy === item.id ? 'Формирование…' : 'Сформировать AI-отчёт'}</button>}{reports[item.id] && <div className="ai-report"><h3>Итоговый отчёт</h3><p>{reports[item.id].summary}</p><small>{reports[item.id].source === 'openai_compatible' ? `AI-модель: ${reports[item.id].model}` : 'Локальное автоматическое резюме'}</small></div>}</div>)}</div>
  </>;
}

function Admin({ session }: { session: Session | null }) {
  const [users, setUsers] = useState<User[]>([]); const [error, setError] = useState<unknown>(null);
  useEffect(() => { if (session) api<{ items: User[] }>('/admin/users', { token: session.token }).then(data => setUsers(data.items)).catch(setError); }, [session]);
  if (!session) return <Navigate to="/login" />;
  const setRole = async (id: string, role: Role) => { try { await api(`/admin/users/${id}`, { method: 'PATCH', token: session.token, body: { role } }); setUsers(items => items.map(item => item.id === id ? { ...item, role } : item)); } catch (reason) { setError(reason); } };
  return <section><h1>Пользователи</h1><Message error={error} /><div className="table-wrap"><table><thead><tr><th>Имя</th><th>Email</th><th>UUID</th><th>Роль</th></tr></thead><tbody>{users.map(user => <tr key={user.id}><td>{user.display_name}</td><td>{user.email}</td><td className="mono">{user.id}</td><td><select value={user.role} onChange={event => setRole(user.id, event.target.value as Role)}><option value="VOTER">Избиратель</option><option value="ORGANIZER">Организатор</option><option value="ADMIN">Администратор</option></select></td></tr>)}</tbody></table></div></section>;
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  return <Layout session={session} onLogout={() => setSession(null)}><Routes>
    <Route path="/" element={<Home />} /><Route path="/login" element={<Login onLogin={setSession} />} /><Route path="/register" element={<Register />} />
    <Route path="/elections" element={<Elections session={session} />} /><Route path="/elections/:id" element={<ElectionPage session={session} />} />
    <Route path="/verify" element={<VerifyPage />} /><Route path="/public/elections/:id" element={<PublicResults />} />
    <Route path="/organizer" element={<Organizer session={session} />} /><Route path="/admin" element={<Admin session={session} />} /><Route path="*" element={<Navigate to="/" />} />
  </Routes></Layout>;
}
