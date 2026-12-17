import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { DashboardPage } from './pages/DashboardPage';
import { LandingPage } from './pages/LandingPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { TripSetupPage } from './pages/TripSetupPage';
import { TripStatusPage } from './pages/TripStatusPage';

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<LandingPage />} />
          <Route path="/airports/:code" element={<DashboardPage />} />
          <Route path="/trips/new" element={<TripSetupPage />} />
          <Route path="/trips/:id" element={<TripStatusPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
