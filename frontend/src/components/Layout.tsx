import { cn } from '@/lib/utils';
import { useUIStore } from '@/lib/store';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

interface LayoutProps {
  children: React.ReactNode;
}

export function Layout({ children }: LayoutProps) {
  const { sidebarOpen } = useUIStore();

  return (
    <div className="min-h-screen bg-background">
      <Sidebar />
      <TopBar />
      <main
        className={cn(
          'pt-14 min-h-screen transition-all duration-300',
          sidebarOpen ? 'pl-60' : 'pl-16'
        )}
      >
        <div className="p-6 max-w-[1440px] mx-auto">{children}</div>
      </main>
    </div>
  );
}
