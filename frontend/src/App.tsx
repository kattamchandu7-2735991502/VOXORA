import React from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { ChatbotDrawer } from './components/ChatbotDrawer';
import { PortalLayout } from './components/Layout';
import { ErrorBoundary, ToastProvider } from './components/ui';
import { useAuth } from './context/AuthContext';
import { AuthPage } from './pages/AuthPage';
import { HelpSupportPage } from './pages/HelpSupportPage';
import { LandingPage } from './pages/LandingPage';
import { TrackPage } from './pages/TrackPage';
import { TransparencyPage } from './pages/TransparencyPage';
import { AdminPortalHome } from './pages/admin/AdminPortalHome';
import { CitizenDashboard } from './pages/citizen/CitizenDashboard';
import { GrievanceDetail } from './pages/citizen/GrievanceDetail';
import { ProfileNotifications } from './pages/citizen/ProfileNotifications';
import { SubmitGrievance } from './pages/citizen/SubmitGrievance';
import { PriorityIntelligencePage } from './pages/PriorityIntelligencePage';
import { AdminEscalations } from './pages/gov/AdminEscalations';
import { AllComplaintsAdminPage } from './pages/gov/AllComplaintsAdminPage';
import { AnalyticsMapPage } from './pages/gov/AnalyticsMapPage';
import { DepartmentDashboardPage } from './pages/gov/DepartmentDashboardPage';
import { FeedbackInsightsPage } from './pages/gov/FeedbackInsightsPage';
import { GovDashboard } from './pages/gov/GovDashboard';
import { GovGrievanceDetail } from './pages/gov/GovGrievanceDetail';
import { ReceivedComplaintsPage } from './pages/gov/ReceivedComplaintsPage';
import { SuperAdminOverviewPage } from './pages/gov/SuperAdminOverviewPage';
import type { User, UserRole } from './types';

function getDefaultPath(user: User): string {
  if (user.role === 'citizen') return '/citizen';
  if (user.role === 'super_admin') return '/gov/admin';
  if (user.department_slug) return `/gov/dept/${user.department_slug}`;
  return '/gov';
}

const RootEntry: React.FC = () => {
  const { user, loading } = useAuth();
  const verifyPending = window.sessionStorage.getItem('voxora_verify_pending') === '1';
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-[14px] text-slate-500">
        Loading session...
      </div>
    );
  }
  if (user && !verifyPending) {
    return <Navigate to={getDefaultPath(user)} replace />;
  }
  return <AuthPage />;
};

const Protected: React.FC<{ roles: UserRole[]; children: React.ReactNode }> = ({ roles, children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-[14px] text-slate-500">
        Loading session...
      </div>
    );
  }
  if (!user) return <Navigate to="/" replace />;
  if (!roles.includes(user.role)) {
    return <Navigate to={getDefaultPath(user)} replace />;
  }
  return <PortalLayout>{children}</PortalLayout>;
};

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <ToastProvider>
        <Routes>
          <Route path="/" element={<RootEntry />} />
          <Route path="/home" element={<LandingPage />} />
          <Route path="/track" element={<TrackPage />} />
          <Route path="/transparency" element={<TransparencyPage />} />
          <Route path="/help" element={<HelpSupportPage />} />
          <Route path="/auth" element={<RootEntry />} />

          {/* Citizen Portal */}
          <Route path="/citizen" element={<Protected roles={['citizen']}><CitizenDashboard /></Protected>} />
          <Route path="/citizen/submit" element={<Protected roles={['citizen']}><SubmitGrievance /></Protected>} />
          <Route path="/citizen/priority-intelligence" element={<Protected roles={['citizen']}><PriorityIntelligencePage /></Protected>} />
          <Route path="/citizen/grievances/:id" element={<Protected roles={['citizen']}><GrievanceDetail /></Protected>} />
          <Route path="/citizen/profile" element={<Protected roles={['citizen']}><ProfileNotifications /></Protected>} />

          {/* Legacy /admin routes redirect to unified Government Portal */}
          <Route path="/admin" element={<Navigate to="/gov" replace />} />
          <Route path="/admin/*" element={<Navigate to="/gov" replace />} />

          {/* Government Official Portal */}
          <Route path="/gov" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><GovDashboard /></Protected>} />
          <Route path="/gov/dept/:deptSlug" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><DepartmentDashboardPage /></Protected>} />
          <Route path="/gov/priority-intelligence" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><PriorityIntelligencePage /></Protected>} />
          <Route path="/gov/received" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><ReceivedComplaintsPage /></Protected>} />
          <Route path="/gov/all-complaints" element={<Protected roles={['super_admin', 'dept_admin']}><AllComplaintsAdminPage /></Protected>} />
          <Route path="/gov/grievances/:id" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><GovGrievanceDetail /></Protected>} />
          <Route path="/gov/analytics" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><AnalyticsMapPage /></Protected>} />
          <Route path="/gov/insights" element={<Protected roles={['officer', 'dept_admin', 'super_admin']}><FeedbackInsightsPage /></Protected>} />
          <Route path="/gov/admin" element={<Protected roles={['super_admin']}><SuperAdminOverviewPage /></Protected>} />
          <Route path="/gov/system" element={<Protected roles={['super_admin']}><AdminEscalations /></Protected>} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <ChatbotDrawer />
      </ToastProvider>
    </ErrorBoundary>
  );
};

export default App;
