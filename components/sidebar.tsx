'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Activity,
  CheckCircle2,
  Eye,
  FileText,
  FolderKanban,
  LayoutGrid,
  LogOut,
  Upload,
  X,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { cn } from '@/lib/utils';

const navItems = [
  {
    label: 'Dashboard',
    href: '/dashboard',
    icon: LayoutGrid,
    match: (pathname: string) => pathname === '/dashboard',
  },
  {
    label: 'New Screening',
    href: '/screening',
    icon: Upload,
    match: (pathname: string) => pathname === '/screening',
  },
  {
    label: 'Cases',
    href: '/dashboard#cases',
    icon: FolderKanban,
    match: (pathname: string) => pathname.startsWith('/cases'),
  },
  {
    label: 'Reports',
    href: '/reports',
    icon: FileText,
    match: (pathname: string) => pathname === '/reports',
  },
  {
    label: 'Resolved Cases',
    href: '/resolved',
    icon: CheckCircle2,
    match: (pathname: string) => pathname === '/resolved',
  },
];

interface SidebarProps {
  mobileOpen?: boolean;
  onClose?: () => void;
}

export function Sidebar({ mobileOpen = false, onClose }: SidebarProps) {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  const initials =
    user?.name
      ?.split(' ')
      .map((n) => n[0])
      .join('')
      .slice(0, 2)
      .toUpperCase() || 'OB';

  const handleLogout = async () => {
    onClose?.();
    await logout();
  };

  const sidebarContent = (
    <div className="flex h-full w-64 flex-col bg-white border-r border-[#E2E8F0]">
      {/* Brand */}
      <div className="flex h-16 items-center justify-between px-5 border-b border-[#E2E8F0]">
        <Link
          href="/dashboard"
          onClick={onClose}
          className="flex items-center gap-2.5 text-[#172B4D]"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#2563EB] text-white">
            <Eye className="h-4 w-4" />
          </div>
          <div className="leading-tight">
            <span className="block text-sm font-semibold tracking-tight text-[#172B4D]">
              Off-by-One 2.0
            </span>
            <span className="block text-[11px] text-[#64748B]">DR Research Platform</span>
          </div>
        </Link>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="rounded-md p-1.5 text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#172B4D] md:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1" aria-label="Main navigation">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = item.match(pathname);

          return (
            <Link
              key={item.label}
              href={item.href}
              onClick={onClose}
              className={cn(
                'flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition-colors',
                isActive
                  ? 'bg-[#EFF6FF] text-[#2563EB]'
                  : 'text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#172B4D]'
              )}
            >
              <Icon
                className={cn(
                  'h-4 w-4 shrink-0',
                  isActive ? 'text-[#2563EB]' : 'text-[#64748B]'
                )}
              />
              <span className="truncate">{item.label}</span>
            </Link>
          );
        })}
      </nav>

      {/* Bottom User Profile & Logout */}
      <div className="border-t border-[#E2E8F0] p-3 space-y-2">
        <div className="flex items-center gap-2.5 rounded-md bg-[#F8FAFC] px-3 py-2 border border-[#E2E8F0]">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#EFF6FF] text-xs font-semibold text-[#2563EB]">
            {initials}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-[#172B4D]">
              {user?.name || 'Authenticated User'}
            </p>
            <p className="truncate text-[11px] capitalize text-[#64748B]">
              {user?.role || 'clinician'}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleLogout}
          className="flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium text-[#64748B] transition-colors hover:bg-red-50 hover:text-red-700"
        >
          <LogOut className="h-4 w-4 shrink-0" />
          <span>Logout</span>
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Fixed Sidebar */}
      <aside className="hidden md:flex md:shrink-0">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={onClose}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full">{sidebarContent}</aside>
        </div>
      )}
    </>
  );
}
