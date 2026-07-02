import { useLocation } from 'react-router-dom';
import { cn } from '@/lib/utils';
import { useUIStore } from '@/lib/store';
import {
  LayoutDashboard,
  Inbox,
  Users,
  FileText,
  ClipboardList,
  FlaskConical,
  Bot,
  Settings,
  ChevronLeft,
  ChevronRight,
  Scale,
} from 'lucide-react';

const navItems = [
  { path: '/', label: 'Dashboard', icon: LayoutDashboard },
  { path: '/review-queue', label: 'Review Queue', icon: Inbox },
  { path: '/clients', label: 'Clients', icon: Users },
  { path: '/documents', label: 'Documents', icon: FileText },
  { path: '/audit-log', label: 'Audit Log', icon: ClipboardList },
  { path: '/evaluations', label: 'Evaluations', icon: FlaskConical },
  { path: '/control-plane', label: 'Control Plane', icon: Bot },
  { path: '/settings', label: 'Settings', icon: Settings },
];

export function Sidebar() {
  const location = useLocation();
  const { sidebarOpen, toggleSidebar } = useUIStore();

  return (
    <aside
      className={cn(
        'fixed left-0 top-0 h-full bg-slate-800 text-white z-40 flex flex-col transition-all duration-300 ease-in-out',
        sidebarOpen ? 'w-60' : 'w-16'
      )}
    >
      {/* Logo */}
      <div className="flex items-center h-14 px-3 border-b border-slate-700 flex-shrink-0">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="w-8 h-8 rounded-lg bg-amber-600 flex items-center justify-center flex-shrink-0">
            <Scale className="w-4.5 h-4.5 text-white" />
          </div>
          <span
            className={cn(
              'font-semibold text-sm tracking-tight whitespace-nowrap transition-opacity duration-200',
              sidebarOpen ? 'opacity-100' : 'opacity-0 w-0'
            )}
          >
            CounselBridge
          </span>
        </div>
        <button
          onClick={toggleSidebar}
          className={cn(
            'ml-auto p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-700 transition-colors flex-shrink-0',
            !sidebarOpen && 'mx-auto'
          )}
          title={sidebarOpen ? 'Collapse sidebar' : 'Expand sidebar'}
        >
          {sidebarOpen ? <ChevronLeft className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 py-3 px-2 space-y-0.5 overflow-y-auto">
        {navItems.map((item) => {
          const isActive =
            item.path === '/' ? location.pathname === '/' : location.pathname.startsWith(item.path);
          return (
            <a
              key={item.path}
              href={`/#${item.path}`}
              className={cn(
                'flex items-center gap-3 px-2.5 py-2 rounded-md text-sm font-medium transition-all duration-200 group',
                isActive
                  ? 'bg-slate-700 text-white'
                  : 'text-slate-400 hover:text-white hover:bg-slate-700/50'
              )}
              title={!sidebarOpen ? item.label : undefined}
            >
              <item.icon
                className={cn(
                  'w-[18px] h-[18px] flex-shrink-0',
                  isActive ? 'text-amber-400' : 'text-slate-400 group-hover:text-slate-300'
                )}
              />
              <span
                className={cn(
                  'whitespace-nowrap transition-opacity duration-200',
                  sidebarOpen ? 'opacity-100' : 'opacity-0 w-0 overflow-hidden'
                )}
              >
                {item.label}
              </span>
              {item.path === '/review-queue' && sidebarOpen && (
                <span className="ml-auto bg-amber-600 text-white text-2xs font-bold px-1.5 py-0.5 rounded-full">
                  12
                </span>
              )}
            </a>
          );
        })}
      </nav>

      {/* Footer */}
      <div
        className={cn(
          'px-3 py-3 border-t border-slate-700 text-2xs text-slate-500',
          sidebarOpen ? 'text-left' : 'text-center'
        )}
      >
        {sidebarOpen ? (
          <>
            <p className="font-medium text-slate-400">CounselBridge v1.0.0</p>
            <p className="mt-0.5">Legal AI Operations Platform</p>
          </>
        ) : (
          <span className="text-2xs">v1.0</span>
        )}
      </div>
    </aside>
  );
}
