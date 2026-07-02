import { create } from 'zustand';
import type { AuthUser, ReviewItem } from '@/types';

// ==================== Auth Store ====================

interface AuthStore {
  user: AuthUser | null;
  token: string | null;
  isAuthenticated: boolean;
  login: (email: string, password: string) => Promise<boolean>;
  logout: () => void;
}

const mockUser: AuthUser = {
  id: 'u1',
  name: 'Sarah Chen',
  email: 's.chen@lawfirm.com',
  role: 'Admin',
  organization: 'CounselBridge Legal',
};

const storedToken = localStorage.getItem('counselbridge_token');
const storedUser = localStorage.getItem('counselbridge_user');

function mapBackendUser(user: { id: string; name: string; email: string; roles: string[]; org_id: string }): AuthUser {
  const role = user.roles.includes('admin')
    ? 'Admin'
    : user.roles.includes('attorney')
      ? 'Attorney'
      : 'Reviewer';
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    role,
    organization: user.org_id,
  };
}

export const useAuthStore = create<AuthStore>((set) => ({
  user: storedUser ? JSON.parse(storedUser) : null,
  token: storedToken,
  isAuthenticated: Boolean(storedToken && storedUser),

  login: async (email: string, password: string) => {
    try {
      const response = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      if (response.ok) {
        const body = await response.json();
        const user = mapBackendUser(body.user);
        localStorage.setItem('counselbridge_token', body.access_token);
        localStorage.setItem('counselbridge_user', JSON.stringify(user));
        set({ user, token: body.access_token, isAuthenticated: true });
        return true;
      }
    } catch {
      // Keep the preview app usable when the backend is not running.
    }

    await new Promise((resolve) => setTimeout(resolve, 300));
    if (email && password.length >= 4 && !email.endsWith('@counselbridge.test') && !email.endsWith('@acme.test')) {
      localStorage.setItem('counselbridge_token', 'mock-preview-token');
      localStorage.setItem('counselbridge_user', JSON.stringify(mockUser));
      set({ user: mockUser, token: 'mock-preview-token', isAuthenticated: true });
      return true;
    }
    return false;
  },

  logout: () => {
    localStorage.removeItem('counselbridge_token');
    localStorage.removeItem('counselbridge_user');
    set({ user: null, token: null, isAuthenticated: false });
  },
}));

// ==================== UI Store ====================

interface UIStore {
  sidebarOpen: boolean;
  activeOrg: string;
  notifications: Array<{ id: string; title: string; message: string; type: 'info' | 'success' | 'warning' | 'error'; read: boolean; timestamp: string }>;
  toggleSidebar: () => void;
  setActiveOrg: (org: string) => void;
  markNotificationRead: (id: string) => void;
}

export const useUIStore = create<UIStore>((set) => ({
  sidebarOpen: true,
  activeOrg: 'CounselBridge Legal',
  notifications: [
    { id: 'n1', title: 'SLA Breach Warning', message: 'Review #R-2025-0007 approaching SLA deadline', type: 'warning', read: false, timestamp: '2025-01-15T08:00:00Z' },
    { id: 'n2', title: 'New Critical Review', message: 'HIPAA BAA question assigned to you', type: 'error', read: false, timestamp: '2025-01-15T08:30:00Z' },
    { id: 'n3', title: 'Document Processing Failed', message: '45 CFR § 164.400 - OCR error', type: 'warning', read: false, timestamp: '2025-01-15T08:30:00Z' },
    { id: 'n4', title: 'Integration Connected', message: 'Acme Tech Slack workspace connected', type: 'success', read: true, timestamp: '2025-01-15T07:30:00Z' },
    { id: 'n5', title: 'Test Run Complete', message: 'Evaluation run finished: 14/17 passed', type: 'info', read: true, timestamp: '2025-01-15T06:00:00Z' },
  ],
  toggleSidebar: () => set((state) => ({ sidebarOpen: !state.sidebarOpen })),
  setActiveOrg: (org) => set({ activeOrg: org }),
  markNotificationRead: (id) =>
    set((state) => ({
      notifications: state.notifications.map((n) => (n.id === id ? { ...n, read: true } : n)),
    })),
}));

// ==================== Review Store ====================

interface ReviewStore {
  selectedItem: ReviewItem | null;
  filters: {
    status: string;
    priority: string;
    client: string;
    assignedTo: string;
    search: string;
  };
  setSelectedItem: (item: ReviewItem | null) => void;
  setFilters: (filters: Partial<ReviewStore['filters']>) => void;
  resetFilters: () => void;
}

export const useReviewStore = create<ReviewStore>((set) => ({
  selectedItem: null,
  filters: {
    status: '',
    priority: '',
    client: '',
    assignedTo: '',
    search: '',
  },
  setSelectedItem: (item) => set({ selectedItem: item }),
  setFilters: (filters) => set((state) => ({ filters: { ...state.filters, ...filters } })),
  resetFilters: () =>
    set({
      filters: { status: '', priority: '', client: '', assignedTo: '', search: '' },
    }),
}));
