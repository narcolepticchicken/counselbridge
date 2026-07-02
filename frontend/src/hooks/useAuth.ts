import { useAuthStore } from '@/lib/store';

export function useAuth() {
  const { user, token, isAuthenticated, login, logout } = useAuthStore();

  return {
    user,
    token,
    isAuthenticated,
    login,
    logout,
    isAdmin: user?.role === 'Admin',
    isAttorney: user?.role === 'Attorney',
  };
}
