import { useRef, useState, type FormEvent } from 'react';
import { ApiError, operatorRequest, type OperatorRole } from './api';

export function Account({ signedIn, onChange }: { signedIn: boolean; onChange: (role: OperatorRole | false) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setError('');
    setBusy(true);
    try {
      if (signedIn) {
        await operatorRequest('/auth/logout', {});
        onChange(false);
      } else {
        const response = await operatorRequest('/auth/login', { email: fields.get('email'), password: fields.get('password') });
        const user: { role: OperatorRole } = await response.json();
        onChange(user.role);
      }
      dialog.current?.close();
    } catch (error) {
      setError(error instanceof ApiError && error.status === 401
        ? 'Emailul sau parola este incorectă.' : 'Cererea a eșuat. Încearcă din nou.');
    } finally {
      setBusy(false);
    }
  }

  return <>
    <button type="button" onClick={() => dialog.current?.showModal()}>Contul meu</button>
    <dialog className="panel account" ref={dialog} aria-labelledby="account-title" onClose={() => {
      form.current?.reset();
      setError('');
    }}>
      <form ref={form} onSubmit={submit}>
        <h2 id="account-title">{signedIn ? 'Contul meu' : 'Autentificare'}</h2>
        {!signedIn && <>
          <label>Email <input name="email" type="email" autoComplete="username" maxLength={254} required /></label>
          <label>Parolă <input name="password" type="password" autoComplete="current-password" required /></label>
        </>}
        {error && <p role="alert">{error}</p>}
        <div className="flow">
          <button className="primary" disabled={busy}>{signedIn ? 'Deconectează-te' : 'Autentifică-te'}</button>
          <button type="button" onClick={() => dialog.current?.close()}>Închide</button>
        </div>
      </form>
    </dialog>
  </>;
}
