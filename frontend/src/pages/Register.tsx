import { useState } from 'react';
import type { FormEvent } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { toFriendlyError } from '../api';
import type { FriendlyErrorInfo } from '../api';
import { ErrorState } from '../components/ErrorState';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import type { OrgType } from '../types';

const ORG_TYPE_OPTIONS: { value: OrgType; label: string; hint: string }[] = [
  { value: 'ngo', label: 'NGO', hint: 'Accepts donated items (schools, trusts, shelters)' },
  { value: 'recycler', label: 'Recycler', hint: 'Handles scrap, e-waste & material streams' },
  { value: 'buyer', label: 'Buyer or Refurbisher', hint: 'Buys, repairs or upcycles items' },
];

/** Registration page with Citizen / Partner role toggle and role-specific validation. */
export function Register() {
  const navigate = useNavigate();
  const location = useLocation();
  const { register } = useAuth();
  const { showErrorToast, showToast } = useToast();

  const returnTo = (location.state as { from?: string } | null)?.from;

  const [role, setRole] = useState<'citizen' | 'partner'>('citizen');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState('');
  const [orgName, setOrgName] = useState('');
  const [orgType, setOrgType] = useState<OrgType>('ngo');

  const [validationError, setValidationError] = useState<string | null>(null);
  const [errorInfo, setErrorInfo] = useState<FriendlyErrorInfo | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setValidationError(null);
    setErrorInfo(null);

    if (!name.trim()) {
      setValidationError('Please enter your full name.');
      return;
    }
    if (!email.trim() || !email.includes('@')) {
      setValidationError('Please enter a valid email address.');
      return;
    }
    if (password.length < 8) {
      setValidationError('Password must be at least 8 characters long.');
      return;
    }
    if (!city.trim()) {
      setValidationError('Please enter your city.');
      return;
    }
    if (role === 'partner' && !orgName.trim()) {
      setValidationError('Please enter your organisation name.');
      return;
    }

    setIsSubmitting(true);
    try {
      const createdUser = await register({
        name: name.trim(),
        email: email.trim(),
        password,
        role,
        city: city.trim(),
        ...(role === 'partner'
          ? { org_name: orgName.trim(), org_type: orgType }
          : {}),
      });
      showToast('Account created!', 'info', 'Welcome to SecondLife AI');
      if (createdUser.role === 'partner') {
        navigate('/partner', { replace: true });
      } else if (returnTo && returnTo.startsWith('/')) {
        navigate(returnTo, { replace: true });
      } else {
        navigate('/', { replace: true });
      }
    } catch (err) {
      setErrorInfo(toFriendlyError(err, 'Registration failed.'));
      showErrorToast(err, 'Registration failed.');
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl">
          Create your account
        </h1>
        <p className="text-sm text-stone-600 sm:text-base">
          Join as a Citizen to share items or as a Partner organisation in your city.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        noValidate
        className="space-y-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm sm:p-6"
      >
        {/* Role toggle */}
        <div>
          <span className="block text-sm font-semibold text-stone-800">I am registering as</span>
          <div className="mt-2 grid grid-cols-2 gap-2.5" role="group" aria-label="Account role">
            <button
              type="button"
              onClick={() => {
                setRole('citizen');
                setValidationError(null);
              }}
              aria-pressed={role === 'citizen'}
              className={`min-h-[48px] rounded-xl border px-3 py-2 text-sm font-bold transition ${
                role === 'citizen'
                  ? 'border-emerald-700 bg-emerald-700 text-white shadow-sm'
                  : 'border-stone-300 bg-stone-50 text-stone-800 hover:border-emerald-500'
              }`}
            >
              Citizen
            </button>
            <button
              type="button"
              onClick={() => {
                setRole('partner');
                setValidationError(null);
              }}
              aria-pressed={role === 'partner'}
              className={`min-h-[48px] rounded-xl border px-3 py-2 text-sm font-bold transition ${
                role === 'partner'
                  ? 'border-emerald-700 bg-emerald-700 text-white shadow-sm'
                  : 'border-stone-300 bg-stone-50 text-stone-800 hover:border-emerald-500'
              }`}
            >
              Partner
            </button>
          </div>
        </div>

        <div>
          <label htmlFor="reg-name" className="block text-sm font-semibold text-stone-800">
            Full name
          </label>
          <input
            id="reg-name"
            type="text"
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Ananya Rao"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        <div>
          <label htmlFor="reg-email" className="block text-sm font-semibold text-stone-800">
            Email
          </label>
          <input
            id="reg-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        <div>
          <label htmlFor="reg-password" className="block text-sm font-semibold text-stone-800">
            Password
          </label>
          <input
            id="reg-password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="At least 8 characters"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        {role === 'partner' && (
          <>
            <div>
              <label
                htmlFor="reg-org-name"
                className="block text-sm font-semibold text-stone-800"
              >
                Organisation name
              </label>
              <input
                id="reg-org-name"
                type="text"
                value={orgName}
                onChange={(e) => setOrgName(e.target.value)}
                placeholder="e.g. GreenCycle Community Hub"
                className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
              />
            </div>

            <div>
              <span className="block text-sm font-semibold text-stone-800">
                Organisation type
              </span>
              <div className="mt-2 space-y-2">
                {ORG_TYPE_OPTIONS.map((opt) => {
                  const selected = orgType === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setOrgType(opt.value)}
                      aria-pressed={selected}
                      className={`flex min-h-[48px] w-full flex-col items-start rounded-xl border px-3.5 py-2.5 text-left transition ${
                        selected
                          ? 'border-emerald-700 bg-emerald-50 text-emerald-950 ring-2 ring-emerald-600'
                          : 'border-stone-200 bg-stone-50 text-stone-800 hover:border-emerald-400'
                      }`}
                    >
                      <span className="text-sm font-bold">{opt.label}</span>
                      <span className="text-xs text-stone-600">{opt.hint}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </>
        )}

        <div>
          <label htmlFor="reg-city" className="block text-sm font-semibold text-stone-800">
            City
          </label>
          <input
            id="reg-city"
            type="text"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="e.g. Bengaluru"
            className="mt-1.5 min-h-[44px] w-full rounded-xl border border-stone-300 px-3.5 py-2 text-sm text-stone-900 focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-200"
          />
        </div>

        {role === 'partner' && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-950">
            New partner accounts require verification by the SecondLife team before viewing open
            listings.
          </p>
        )}

        {validationError && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm font-medium text-red-900"
          >
            {validationError}
          </div>
        )}

        {errorInfo && (
          <ErrorState
            title={errorInfo.title}
            message={errorInfo.message}
            kind={errorInfo.kind}
          />
        )}

        <button
          type="submit"
          disabled={isSubmitting}
          className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-5 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:opacity-65"
        >
          {isSubmitting && (
            <span
              className="h-5 w-5 animate-spin rounded-full border-2 border-white border-t-transparent"
              aria-hidden="true"
            />
          )}
          {isSubmitting ? 'Creating account…' : 'Create account'}
        </button>

        <p className="text-center text-sm text-stone-600">
          Already have an account?{' '}
          <Link
            to="/login"
            state={location.state}
            className="font-semibold text-emerald-800 underline"
          >
            Login
          </Link>
        </p>
      </form>
    </div>
  );
}
