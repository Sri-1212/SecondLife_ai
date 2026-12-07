import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

interface NavLinkDef {
  to: string;
  label: string;
  end?: boolean;
}

const LOGGED_OUT_LINKS: NavLinkDef[] = [
  { to: '/', label: 'Home', end: true },
  { to: '/market', label: 'Marketplace' },
  { to: '/about', label: 'About' },
  { to: '/login', label: 'Login' },
  { to: '/register', label: 'Register' },
];

const CITIZEN_LINKS: NavLinkDef[] = [
  { to: '/', label: 'Home', end: true },
  { to: '/market', label: 'Marketplace' },
  { to: '/my-listings', label: 'My listings' },
  { to: '/impact', label: 'Impact' },
  { to: '/account', label: 'Account' },
];

const PARTNER_LINKS: NavLinkDef[] = [
  { to: '/market', label: 'Marketplace' },
  { to: '/partner', label: 'Partner dashboard' },
  { to: '/account', label: 'Account' },
];

/** Top navigation bar adapting links by authentication status and role. */
export function Navbar() {
  const navigate = useNavigate();
  const { isAuthenticated, role, user, logout } = useAuth();

  const links = !isAuthenticated
    ? LOGGED_OUT_LINKS
    : role === 'partner'
      ? PARTNER_LINKS
      : CITIZEN_LINKS;

  function handleLogout() {
    logout();
    navigate('/login');
  }

  return (
    <header className="no-print sticky top-0 z-20 border-b border-stone-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-4xl flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <NavLink
          to={role === 'partner' ? '/partner' : '/'}
          className="flex items-center gap-2.5 self-start"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-700 text-white shadow-sm">
            <svg
              className="h-5 w-5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z" />
              <path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12" />
            </svg>
          </span>
          <div>
            <span className="block text-lg font-bold leading-tight tracking-tight text-stone-900">
              SecondLife AI
            </span>
            <span className="block text-xs text-emerald-700">
              {isAuthenticated && user
                ? [user.name || user.org_name || user.email, user.city].filter(Boolean).join(' · ')
                : 'Reuse & Upcycle Guide'}
            </span>
          </div>
        </NavLink>

        <nav
          aria-label="Primary navigation"
          className="flex flex-wrap items-center gap-1.5"
        >
          {links.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={Boolean(item.end)}
              className={({ isActive }) =>
                `inline-flex min-h-[44px] items-center rounded-xl px-3.5 py-2 text-sm font-medium transition ${
                  isActive
                    ? 'bg-emerald-700 text-white shadow-sm'
                    : 'text-stone-700 hover:bg-emerald-50 hover:text-emerald-900'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}

          {isAuthenticated && (
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex min-h-[44px] items-center rounded-xl border border-stone-200 px-3.5 py-2 text-sm font-medium text-stone-700 transition hover:border-red-200 hover:bg-red-50 hover:text-red-800"
            >
              Logout
            </button>
          )}
        </nav>
      </div>
    </header>
  );
}
