import React from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AlertProvider } from './context/AlertContext';
import { FarmerDashboard } from './pages/FarmerDashboard';
import { LoginPage } from './pages/LoginPage';
import './styles/index.css';
import './styles/components.css';
import './styles/dashboard.css';

/** Inner component so it can consume AuthContext */
const AppRoutes: React.FC = () => {
  const { user } = useAuth();
  return user ? (
    <AlertProvider>
      <FarmerDashboard />
    </AlertProvider>
  ) : (
    <LoginPage />
  );
};

export const App: React.FC = () => (
  <AuthProvider>
    <AppRoutes />
  </AuthProvider>
);

export default App;
