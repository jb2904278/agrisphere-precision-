import React from 'react';
import { AlertProvider } from './context/AlertContext';
import { FarmerDashboard } from './pages/FarmerDashboard';
import './styles/index.css';
import './styles/components.css';
import './styles/dashboard.css';

export const App: React.FC = () => {
  return (
    <AlertProvider>
      <FarmerDashboard />
    </AlertProvider>
  );
};

export default App;
