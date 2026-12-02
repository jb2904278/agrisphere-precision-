import React from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AlertProvider } from './context/AlertContext';
import { FarmerDashboard } from './pages/FarmerDashboard';
import { BuyerDashboard } from './pages/BuyerDashboard';
import { LoginPage } from './pages/LoginPage';
import './styles/index.css';
import './styles/components.css';
import './styles/dashboard.css';

/** Inner component so it can consume AuthContext */
const AppRoutes: React.FC = () => {
  const { user } = useAuth();
  if (!user) {
    return <LoginPage />;
  }
  if (user.role === 'BUYER') {
    return <BuyerDashboard />;
  }
  return (
    <AlertProvider>
      <FarmerDashboard />
    </AlertProvider>
  );
};

export const App: React.FC = () => (
  <AuthProvider>
    <AppRoutes />
  </AuthProvider>
);

export default App;
