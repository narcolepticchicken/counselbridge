import { useState } from 'react';
import { cn } from '@/lib/utils';
import { useUIStore, useAuthStore } from '@/lib/store';
import { useAuth } from '@/hooks/useAuth';
import {
  Search,
  Bell,
  ChevronDown,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  LogOut,
  User,
  Building2,
} from 'lucide-react';

export function TopBar() {
  const { sidebarOpen } = useUIStore();
  const { logout } = useAuth();
  const { user } = useAuthStore();
  const [showNotifications, setShowNotifications] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [showOrgMenu, setShowOrgMenu] = useState(false);

  const notifications = useUIStore((s) => s.notifications);
  const markRead = useUIStore((s) => s.markNotificationRead);
  const unreadCount = notifications.filter((n) => !n.read).length;

  const notificationIcon = (type: string) => {
    switch (type) {
      case 'success':
        return <CheckCircle2 className="w-4 h-4 text-emerald-500" />;
      case 'warning':
        return <AlertTriangle className="w-4 h-4 text-amber-500" />;
      case 'error':
        return <XCircle className="w-4 h-4 text-red-500" />;
      default:
        return <Bell className="w-4 h-4 text-slate-400" />;
    }
  };

  return (
    <header
      className={cn(
        'fixed top-0 right-0 h-14 bg-white border-b border-border z-30 flex items-center justify-between px-4 transition-all duration-300',
        sidebarOpen ? 'left-60' : 'left-16'
      )}
    >
      {/* Search */}
      <div className="flex items-center gap-3 flex-1 max-w-xl">
        <div className="relative flex-1">
          <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search reviews, clients, documents..."
            className="w-full pl-9 pr-3 py-1.5 text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-accent/30 focus:border-accent transition-all placeholder:text-slate-400"
          />
        </div>
      </div>

      {/* Right side */}
      <div className="flex items-center gap-2">
        {/* Organization selector */}
        <div className="relative">
          <button
            onClick={() => setShowOrgMenu(!showOrgMenu)}
            className="flex items-center gap-2 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 rounded-lg transition-colors"
          >
            <Building2 className="w-4 h-4 text-slate-500" />
            <span className="hidden sm:inline">CounselBridge Legal</span>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          </button>
          {showOrgMenu && (
            <>
              <div className="fixed inset-0 z-40" onClick={() => setShowOrgMenu(false)} />
              <div className="absolute right-0 top-full mt-1 w-56 bg-white rounded-lg shadow-lg border border-border py-1 z-50">
                <div className="px-3 py-1.5 text-2xs font-semibold text-slate-500 uppercase tracking-wide">Organizations</div>
                <button className="w-full text-left px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-emerald-500" />
                  CounselBridge Legal
                </button>
                <button className="w-full text-left px-3 py-2 text-sm text-slate-500 hover:bg-slate-50 flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-slate-300" />
                  CounselBridge Demo
                </button>
              </div>
            </>
          )}
        </div>

        {/* System status */}
        <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 bg-emerald-50 rounded-full">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          <span className="text-2xs font-medium text-emerald-700">Online</span>
        </div>

        {/* Notifications */}
        <div className="relative">
          <button
            onClick={() => setShowNotifications(!showNotifications)}
            className="relative p-2 text-slate-500 hover:bg-slate-50 rounded-lg transition-colors"
          >
            <Bell className="w-[18px] h-[18px]" />
            {unreadCount > 0 && (
              <span className="absolute top-1 right-1 w-4 h-4 bg-red-500 text-white text-2xs font-bold rounded-full flex items-center justify-center">
                {unreadCount}
              </span>
            )}
          </button>
          {showNotifications && (
            <>
              <div className="fixed inset-0 z-40" onClick={() => setShowNotifications(false)} />
              <div className="absolute right-0 top-full mt-1 w-80 bg-white rounded-lg shadow-lg border border-border py-1 z-50 max-h-96 overflow-y-auto">
                <div className="flex items-center justify-between px-3 py-2 border-b border-border">
                  <span className="text-sm font-semibold text-foreground">Notifications</span>
                  <span className="text-2xs text-muted-foreground">{unreadCount} unread</span>
                </div>
                {notifications.map((n) => (
                  <button
                    key={n.id}
                    onClick={() => markRead(n.id)}
                    className={cn(
                      'w-full text-left px-3 py-2.5 hover:bg-slate-50 transition-colors flex items-start gap-2.5',
                      !n.read && 'bg-amber-50/30'
                    )}
                  >
                    {notificationIcon(n.type)}
                    <div className="flex-1 min-w-0">
                      <p className={cn('text-xs font-medium', !n.read ? 'text-foreground' : 'text-slate-600')}>
                        {n.title}
                      </p>
                      <p className="text-2xs text-muted-foreground mt-0.5 truncate">{n.message}</p>
                    </div>
                    {!n.read && <span className="w-1.5 h-1.5 rounded-full bg-amber-500 mt-1 flex-shrink-0" />}
                  </button>
                ))}
              </div>
            </>
          )}
        </div>

        {/* User menu */}
        <div className="relative">
          <button
            onClick={() => setShowUserMenu(!showUserMenu)}
            className="flex items-center gap-2 pl-2 pr-1 py-1 hover:bg-slate-50 rounded-lg transition-colors"
          >
            <div className="w-7 h-7 rounded-full bg-slate-700 text-white text-xs font-semibold flex items-center justify-center">
              {user?.name.charAt(0)}
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400" />
          </button>
          {showUserMenu && (
            <>
              <div className="fixed inset-0 z-40" onClick={() => setShowUserMenu(false)} />
              <div className="absolute right-0 top-full mt-1 w-52 bg-white rounded-lg shadow-lg border border-border py-1 z-50">
                <div className="px-3 py-2 border-b border-border">
                  <p className="text-sm font-semibold text-foreground">{user?.name}</p>
                  <p className="text-2xs text-muted-foreground">{user?.email}</p>
                  <span className="inline-block mt-1 px-1.5 py-0.5 bg-slate-100 text-slate-600 text-2xs font-medium rounded">
                    {user?.role}
                  </span>
                </div>
                <button className="w-full text-left px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 flex items-center gap-2">
                  <User className="w-4 h-4 text-slate-400" />
                  Profile
                </button>
                <button
                  onClick={() => logout()}
                  className="w-full text-left px-3 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2"
                >
                  <LogOut className="w-4 h-4" />
                  Logout
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
