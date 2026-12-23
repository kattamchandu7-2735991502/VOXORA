import React, { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Bell, ChevronDown, LayoutDashboard, LogIn, LogOut, Menu, ShieldCheck, X } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLang } from '../context/LangContext';
import { Logo } from './Logo';
import { AccessibilityBar } from './ui';

interface DropdownGroup {
  label: string;
  items: { to: string; label: string }[];
}

const NavDropdown: React.FC<{ group: DropdownGroup; activePath: string }> = ({ group, activePath }) => {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  useEffect(() => {
    setOpen(false);
  }, [activePath]);

  const isGroupActive = group.items.some((i) => i.to === activePath);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={`vxr-nav-label inline-flex items-center gap-1 px-3 h-9 rounded-[8px] text-[14px] font-medium whitespace-nowrap transition ${
          isGroupActive || open
            ? 'bg-[#FFFFE3]/20 text-[#FFFFE3]'
            : 'text-[#FFFFE3] hover:bg-[#FFFFE3]/15'
        }`}
      >
        <span>{group.label}</span>
        <ChevronDown
          className={`w-3.5 h-3.5 transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
          strokeWidth={2}
        />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute left-0 top-full mt-2 min-w-[200px] rounded-[10px] bg-white border border-[#CBCBCB] shadow-[0_10px_28px_rgba(74,74,74,0.14)] py-1.5 z-40"
        >
          {group.items.map((item) => {
            const active = activePath === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                role="menuitem"
                onClick={() => setOpen(false)}
                className={`block px-4 py-2 text-[13px] font-medium transition ${
                  active
                    ? 'bg-[#EEF2F5] text-[#6D8196]'
                    : 'text-[#4A4A4A] hover:bg-[#F4F4DF]'
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
};

const UserMenu: React.FC<{
  fullName: string;
  subtitle: string;
  badge: string;
  profileTo: string;
  profileLabel: string;
  onLogout: () => void;
}> = ({ fullName, subtitle, badge, profileTo, profileLabel, onLogout }) => {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const displayName = fullName
    .split(/\s+/)
    .filter(Boolean)
    .map((p) => p[0].toUpperCase() + p.slice(1))
    .join(' ');
  const initials = fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('') || 'U';

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="vxr-nav-label inline-flex items-center gap-2 pl-1.5 pr-2.5 h-9 rounded-full bg-[#FFFFE3]/15 hover:bg-[#FFFFE3]/25 border border-[#FFFFE3]/25 text-[#FFFFE3] transition"
      >
        <span className="w-6 h-6 rounded-full bg-[#FFFFE3] text-[#4A4A4A] text-[11px] font-semibold inline-flex items-center justify-center shrink-0">
          {initials}
        </span>
        <span className="hidden md:inline text-[13px] font-medium truncate max-w-[130px]">
          {displayName}
        </span>
        <ChevronDown
          className={`w-3.5 h-3.5 transition-transform duration-150 ${open ? 'rotate-180' : ''}`}
          strokeWidth={2}
        />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 top-full mt-2 w-60 rounded-[12px] bg-white border border-[#CBCBCB] shadow-[0_12px_32px_rgba(74,74,74,0.16)] overflow-hidden z-40"
        >
          <div className="px-4 py-3.5 border-b border-[#CBCBCB] flex items-center gap-3">
            <div className="w-9 h-9 rounded-full bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-semibold flex items-center justify-center shrink-0">
              {initials}
            </div>
            <div className="min-w-0">
              <div className="text-[14px] font-semibold text-[#4A4A4A] truncate">{displayName}</div>
              <div className="text-[12px] text-[#6E6E6E] truncate">{subtitle}</div>
            </div>
          </div>

          <div className="px-3 py-2 border-b border-[#E5E5E5]">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-[#EEF2F5] text-[#6D8196]">
              <ShieldCheck className="w-3 h-3" /> {badge}
            </span>
          </div>

          <div className="p-1.5 space-y-0.5">
            <Link
              to={profileTo}
              role="menuitem"
              onClick={() => setOpen(false)}
              className="flex items-center gap-2 px-3 py-2 rounded-[8px] text-[13px] font-medium text-[#4A4A4A] hover:bg-[#F4F4DF] transition"
            >
              {profileLabel === 'Notifications & Profile' ? (
                <Bell className="w-4 h-4 text-[#6D8196]" />
              ) : (
                <LayoutDashboard className="w-4 h-4 text-[#6D8196]" />
              )}
              <span>{profileLabel}</span>
            </Link>
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setOpen(false);
                onLogout();
              }}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-[8px] text-[13px] font-medium text-[#B91C1C] hover:bg-red-50 transition"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export const PublicNavbar: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLang();
  const location = useLocation();
  const [open, setOpen] = useState(false);

  const portalPath = user
    ? user.role === 'citizen'
      ? '/citizen'
      : user.role === 'super_admin'
      ? '/gov/admin'
      : user.department_slug
      ? `/gov/dept/${user.department_slug}`
      : '/gov'
    : '/auth';

  const groups: DropdownGroup[] = [
    {
      label: 'Portals',
      items: [
        { to: user?.role === 'citizen' ? '/citizen' : '/auth?portal=citizen', label: t('citizenPortal') },
        { to: user && user.role !== 'citizen' ? portalPath : '/auth?portal=government', label: t('govPortal') },
      ],
    },
    {
      label: 'Services',
      items: [
        { to: '/track', label: t('track') },
        { to: '/transparency', label: t('transparency') },
        { to: '/help', label: t('help') },
      ],
    },
  ];

  return (
    <header className="vxr-topbar sticky top-0 z-30 bg-[#6D8196] border-b border-[#596B7E]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <div className="flex items-center gap-6 min-w-0">
          <Link to="/" className="shrink-0">
            <Logo dark />
          </Link>
          <nav aria-label="Main navigation" className="hidden md:flex items-center gap-1">
            {groups.map((g) => (
              <NavDropdown key={g.label} group={g} activePath={location.pathname} />
            ))}
          </nav>
        </div>

        <div className="hidden md:flex items-center gap-2.5 shrink-0">
          <AccessibilityBar />
          <Link
            to={portalPath}
            className="vxr-primary-cta inline-flex items-center gap-1.5 justify-center px-4 h-9 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium hover:bg-[#363636] transition whitespace-nowrap"
          >
            <LogIn className="w-3.5 h-3.5" strokeWidth={1.75} />
            {user ? t('openPortal') : t('signIn')}
          </Link>
        </div>

        <div className="flex md:hidden items-center gap-2 shrink-0">
          <Link
            to={portalPath}
            className="vxr-primary-cta inline-flex items-center gap-1 px-3 h-9 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium whitespace-nowrap"
          >
            {user ? 'Portal' : 'Sign in'}
          </Link>
          <button
            className="p-2 rounded-[8px] bg-[#FFFFE3]/90 text-[#4A4A4A]"
            aria-label="Toggle menu"
            onClick={() => setOpen(!open)}
          >
            {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {open && (
        <div className="md:hidden border-t border-[#596B7E] bg-white px-4 py-3 space-y-3">
          {groups.map((g) => (
            <div key={g.label} className="space-y-1">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[#6E6E6E]">{g.label}</div>
              {g.items.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  onClick={() => setOpen(false)}
                  className="block py-1.5 text-[14px] font-medium text-[#4A4A4A]"
                >
                  {item.label}
                </Link>
              ))}
            </div>
          ))}
          <div className="pt-2 border-t border-[#CBCBCB]">
            <AccessibilityBar />
          </div>
        </div>
      )}
    </header>
  );
};

export const PublicFooter: React.FC = () => (
  <footer className="border-t border-[#D5D4CE] bg-white mt-16">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-10 grid grid-cols-1 md:grid-cols-3 gap-8">
      <div>
        <Logo />
        <p className="text-[13px] text-[#6B6785] mt-3 max-w-xs">
          Multilingual citizen grievance redressal, explainable routing, and multi-department coordination platform.
        </p>
      </div>
      <div className="space-y-2 text-[13px]">
        <div className="font-semibold text-[#14083A]">Public Services</div>
        <Link to="/track" className="block text-[#6B6785] hover:text-[#8B5CFF]">Track Grievance (Zero PII)</Link>
        <Link to="/transparency" className="block text-[#6B6785] hover:text-[#8B5CFF]">Public Transparency</Link>
        <Link to="/auth" className="block text-[#6B6785] hover:text-[#8B5CFF]">Citizen & Government Sign In</Link>
      </div>
      <div className="text-[12px] text-[#6B6785] space-y-2">
        <div className="font-semibold text-[#14083A] text-[13px]">Privacy & Prototype Notice</div>
        <p>
          Designed with DPDP Act 2023 data-minimization principles. Public pages display zero personal data.
        </p>
        <p className="text-orange-800 bg-orange-50 border border-orange-200 rounded-[8px] p-2.5">
          Prototype Disclaimer: Synthetic demo data, local ML analysis, and demo OTPs are active. Not connected to live government portals or SMS gateways.
        </p>
      </div>
    </div>
  </footer>
);

export const PortalLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout } = useAuth();
  const { t } = useLang();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const isCitizen = user?.role === 'citizen';
  const deptPath = user?.department_slug ? `/gov/dept/${user.department_slug}` : '/gov';
  const homePath = isCitizen
    ? '/citizen'
    : user?.role === 'super_admin'
    ? '/gov/admin'
    : deptPath;

  const groups: DropdownGroup[] = isCitizen
    ? [
        {
          label: 'Grievances',
          items: [
            { to: '/citizen', label: t('dashboard') },
            { to: '/citizen/submit', label: t('submitGrievance') },
            { to: '/citizen/priority-intelligence', label: 'Priority Intelligence' },
          ],
        },
        {
          label: 'Account',
          items: [{ to: '/citizen/profile', label: t('notificationsProfile') }],
        },
        {
          label: 'Support',
          items: [{ to: '/help', label: t('helpSupport') }],
        },
      ]
    : user?.role === 'super_admin'
    ? [
        {
          label: 'Control',
          items: [
            { to: '/gov/admin', label: 'System Overview' },
            { to: '/gov/system', label: 'Escalations & Audit' },
          ],
        },
        {
          label: 'Complaints',
          items: [
            { to: '/gov', label: 'Urgency Queue' },
            { to: '/gov/received', label: 'Department Inbox' },
            { to: '/gov/all-complaints', label: 'All Complaints' },
          ],
        },
        {
          label: 'Insights',
          items: [
            { to: '/gov/priority-intelligence', label: 'Priority Intelligence' },
            { to: '/gov/analytics', label: 'Analytics & Map' },
            { to: '/gov/insights', label: 'Feedback & Opinion' },
          ],
        },
      ]
    : [
        {
          label: 'Department',
          items: [
            { to: deptPath, label: 'My Dept Dashboard' },
            { to: '/gov/received', label: 'Department Inbox' },
          ],
        },
        {
          label: 'Cases',
          items: [
            { to: '/gov/priority-intelligence', label: 'Priority Intelligence' },
            { to: '/gov', label: 'Urgency Queue' },
          ],
        },
      ];

  const handleLogout = async () => {
    await logout();
    navigate('/');
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#FFFFE3]">
      <header className="vxr-topbar sticky top-0 z-30 bg-[#6D8196] border-b border-[#596B7E]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          {/* Logo Top Left + Dropdown Nav Links */}
          <div className="flex items-center gap-6 min-w-0">
            <Link to={homePath} className="shrink-0">
              <Logo dark />
            </Link>
            <nav aria-label="Portal navigation" className="hidden lg:flex items-center gap-1">
              {groups.map((g) => (
                <NavDropdown key={g.label} group={g} activePath={location.pathname} />
              ))}
            </nav>
          </div>

          {/* Right Controls: Accessibility + Interactive User Pill + Sign out */}
          <div className="flex items-center gap-2.5 shrink-0">
            <AccessibilityBar />
            <UserMenu
              fullName={user?.full_name || 'User'}
              subtitle={
                isCitizen
                  ? user?.email || 'Citizen Account'
                  : user?.officer_id || user?.email || ''
              }
              badge={
                isCitizen
                  ? 'Citizen'
                  : user?.role === 'super_admin'
                  ? 'Super Admin'
                  : user?.department_name || 'Government'
              }
              profileTo={
                isCitizen
                  ? '/citizen/profile'
                  : user?.role === 'super_admin'
                  ? '/gov/admin'
                  : deptPath
              }
              profileLabel={
                isCitizen
                  ? 'Notifications & Profile'
                  : user?.role === 'super_admin'
                  ? 'System Overview'
                  : 'My Dept Dashboard'
              }
              onLogout={handleLogout}
            />
            <button
              className="lg:hidden p-2 rounded-[8px] bg-[#FFFFE3]/90 text-[#4A4A4A]"
              onClick={() => setMenuOpen(!menuOpen)}
              aria-label="Toggle navigation"
            >
              {menuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile/Tablet Dropdown Drawer */}
        {menuOpen && (
          <div className="lg:hidden border-t border-[#596B7E] bg-white px-4 py-3 space-y-3">
            {groups.map((g) => (
              <div key={g.label} className="space-y-1">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-[#6E6E6E]">
                  {g.label}
                </div>
                {g.items.map((item) => {
                  const active = location.pathname === item.to;
                  return (
                    <Link
                      key={item.to}
                      to={item.to}
                      onClick={() => setMenuOpen(false)}
                      className={`block px-3 py-2 rounded-[8px] text-[14px] font-medium ${
                        active ? 'bg-[#EEF2F5] text-[#6D8196]' : 'text-[#4A4A4A] hover:bg-[#F4F4DF]'
                      }`}
                    >
                      {item.label}
                    </Link>
                  );
                })}
              </div>
            ))}
            <button
              onClick={handleLogout}
              className="w-full h-10 rounded-[8px] bg-[#4A4A4A] text-[#FFFFE3] text-[13px] font-medium hover:bg-[#363636]"
            >
              Sign out
            </button>
          </div>
        )}
      </header>

      <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">{children}</main>
    </div>
  );
};
