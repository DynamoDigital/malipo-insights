import { useState } from 'react';
import { login, registerRequest, registerValidate, resendOtp } from '../auth.js';

// Three screens: sign in, register (collect details -> OTP), verify OTP.
export default function Login({ onAuthed }) {
  const [screen, setScreen] = useState('login'); // 'login' | 'register' | 'verify'
  const [form, setForm] = useState({
    firstName: '', lastName: '', phoneNumber: '', email: '', password: '',
    idNumber: '', otpChannel: 'EMAIL', marketingConsent: false,
  });
  const [otp, setOtp] = useState('');
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);

  const set = (k) => (e) =>
    setForm((f) => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }));

  const run = async (fn) => {
    setError(null);
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      setError(err.message || 'Something went wrong');
    } finally {
      setBusy(false);
    }
  };

  const doLogin = (e) => {
    e.preventDefault();
    run(async () => {
      await login(form.email, form.password);
      onAuthed();
    });
  };

  const doRegister = (e) => {
    e.preventDefault();
    run(async () => {
      await registerRequest(form);
      setNotice(`We sent a code to your ${form.otpChannel === 'SMS' ? 'phone' : 'email'}.`);
      setScreen('verify');
    });
  };

  const doVerify = (e) => {
    e.preventDefault();
    run(async () => {
      await registerValidate(form.email, otp);
      setNotice('Account verified — please sign in.');
      setScreen('login');
    });
  };

  const field = (label, key, type = 'text', props = {}) => (
    <>
      <label htmlFor={key}>{label}</label>
      <input id={key} type={type} value={form[key]} onChange={set(key)} {...props} />
    </>
  );

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={screen === 'login' ? doLogin : screen === 'register' ? doRegister : doVerify}>
        <h1>Malipo KG Explorer</h1>
        <p className="login-sub">
          {screen === 'login' ? 'Sign in with your Malipo account'
            : screen === 'register' ? 'Create a Malipo account'
            : 'Enter the verification code'}
        </p>

        {screen === 'login' && (
          <>
            {field('Email', 'email', 'email', { autoComplete: 'email', required: true })}
            {field('Password', 'password', 'password', { autoComplete: 'current-password', required: true })}
          </>
        )}

        {screen === 'register' && (
          <>
            {field('First name', 'firstName', 'text', { required: true })}
            {field('Last name', 'lastName', 'text', { required: true })}
            {field('Email', 'email', 'email', { required: true })}
            {field('Phone (+2547…)', 'phoneNumber', 'tel', { required: true })}
            {field('Password', 'password', 'password', { autoComplete: 'new-password', required: true })}
            {field('ID number', 'idNumber', 'text')}
            <label htmlFor="otpChannel">Send code via</label>
            <select id="otpChannel" value={form.otpChannel} onChange={set('otpChannel')}>
              <option value="EMAIL">Email</option>
              <option value="SMS">SMS</option>
            </select>
          </>
        )}

        {screen === 'verify' && (
          <>
            <label htmlFor="otp">Verification code</label>
            <input id="otp" type="text" inputMode="numeric" value={otp} onChange={(e) => setOtp(e.target.value)} required />
            <button type="button" className="login-toggle" disabled={busy}
              onClick={() => run(async () => { await resendOtp(form.email, form.otpChannel); setNotice('Code resent.'); })}>
              Resend code
            </button>
          </>
        )}

        {notice && <div className="login-notice">{notice}</div>}
        {error && <div className="login-error">{error}</div>}

        <button type="submit" disabled={busy}>
          {busy ? '…' : screen === 'login' ? 'Sign in' : screen === 'register' ? 'Create account' : 'Verify'}
        </button>

        {screen !== 'verify' && (
          <button type="button" className="login-toggle"
            onClick={() => { setScreen(screen === 'register' ? 'login' : 'register'); setError(null); setNotice(null); }}>
            {screen === 'register' ? 'Have an account? Sign in' : 'No account? Register'}
          </button>
        )}
      </form>
    </div>
  );
}
