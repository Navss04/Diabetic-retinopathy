'use client';

import { usePathname } from 'next/navigation';
import { LogOut, Menu } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';

function getPageMeta(pathname: string): { title: string; subtitle: string } {
  if (pathname === '/dashboard') {
    return {
      title: 'Dashboard',
      subtitle: 'Overview of screening activity and case management',
    };
  }
  if (pathname === '/screening') {
    return {
      title: 'New Screening',
      subtitle: 'Upload a retinal fundus image for research analysis',
    };
  }
  if (pathname.startsWith('/cases/')) {
    return {
      title: 'Case Details',
      subtitle: 'Retinal viewer, model output, and clinician assessment',
    };
  }
  if (pathname === '/reports') {
    return {
      title: 'Reports',
      subtitle: 'Generated PDF screening reports',
    };
  }
  if (pathname === '/resolved') {
    return {
      title: 'Resolved Cases',
      subtitle: 'Completed screenings and clinician reviews',
    };
  }
  return {
    title: 'Off-by-One 2.0',
    subtitle: 'Diabetic retinopathy research platform',
  };
}

interface TopNavProps {
  onOpenMobileMenu?: () => void;
}

export function TopNav({ onOpenMobileMenu }: TopNavProps) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const { title, subtitle } = getPageMeta(pathname);

  const handleLogout = async () => {
    await logout();
  };

  const initials =
    user?.name
      ?.split(' ')
      .map((n) => n[0])
      .join('')
      .slice(0, 2)
      .toUpperCase() || 'OB';

  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-[#E2E8F0] bg-white px-4 sm:px-6">
      <div className="flex items-center gap-3 min-w-0">
        {onOpenMobileMenu && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={onOpenMobileMenu}
            aria-label="Open navigation menu"
            className="md:hidden text-[#172B4D] hover:bg-[#F8FAFC]"
          >
            <Menu className="h-5 w-5" />
          </Button>
        )}
        <div className="min-w-0">
          <h1 className="truncate text-base sm:text-lg font-semibold text-[#172B4D]">
            {title}
          </h1>
          <p className="hidden sm:block truncate text-xs text-[#64748B]">{subtitle}</p>
        </div>
      </div>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            className="h-10 gap-2.5 px-2 hover:bg-[#F8FAFC] text-[#172B4D]"
          >
            <Avatar className="h-8 w-8 border border-[#E2E8F0]">
              <AvatarFallback className="bg-[#EFF6FF] text-[#2563EB] text-xs font-semibold">
                {initials}
              </AvatarFallback>
            </Avatar>
            <div className="hidden sm:block text-left">
              <p className="text-sm font-medium leading-none text-[#172B4D]">{user?.name}</p>
              <p className="mt-1 text-xs leading-none capitalize text-[#64748B]">{user?.role}</p>
            </div>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56 border-[#E2E8F0] bg-white">
          <DropdownMenuLabel className="font-normal">
            <div className="flex flex-col space-y-1">
              <p className="text-sm font-medium leading-none text-[#172B4D]">{user?.name}</p>
              <p className="text-xs leading-none text-[#64748B]">{user?.email}</p>
            </div>
          </DropdownMenuLabel>
          <DropdownMenuSeparator className="bg-[#E2E8F0]" />
          <DropdownMenuItem
            onClick={handleLogout}
            className="text-red-700 focus:bg-red-50 focus:text-red-700"
          >
            <LogOut className="mr-2 h-4 w-4" />
            Sign Out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
