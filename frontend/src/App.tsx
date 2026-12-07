import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Navbar } from './components/Navbar';
import { ProtectedRoute } from './components/ProtectedRoute';
import { RoleRoute } from './components/RoleRoute';
import { ToastContainer } from './components/ToastContainer';
import { UnverifiedPartnerBanner } from './components/UnverifiedPartnerBanner';
import { AppProvider } from './context/AppContext';
import { AuthProvider } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import { About } from './pages/About';
import { Account } from './pages/Account';
import { ForgotPassword } from './pages/ForgotPassword';
import { History } from './pages/History';
import { Impact } from './pages/Impact';
import { Login } from './pages/Login';
import { Market } from './pages/Market';
import { MarketDetail } from './pages/MarketDetail';
import { MyListings } from './pages/MyListings';
import { PartnerDashboard } from './pages/PartnerDashboard';
import { PathDetail } from './pages/PathDetail';
import { Paths } from './pages/Paths';
import { PlanView } from './pages/PlanView';
import { Profile } from './pages/Profile';
import { Register } from './pages/Register';
import { ResetPassword } from './pages/ResetPassword';
import { Results } from './pages/Results';
import { Upload } from './pages/Upload';

/** Application shell with auth/app state providers, toast notifications, and role-aware routes. */
function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <AppProvider>
          <BrowserRouter>
            <div className="min-h-screen bg-stone-50 text-stone-900">
              <Navbar />
              <main className="mx-auto max-w-3xl space-y-5 px-4 py-6 sm:px-6 sm:py-8">
                <UnverifiedPartnerBanner />
                <ErrorBoundary>
                  <Routes>
                    <Route path="/" element={<Upload />} />
                    <Route path="/paths" element={<Paths />} />
                    <Route path="/paths/donate" element={<PathDetail pathType="donate" />} />
                    <Route path="/paths/sell" element={<PathDetail pathType="sell" />} />
                    <Route path="/paths/recycle" element={<PathDetail pathType="recycle" />} />
                    <Route path="/profile" element={<Profile />} />
                    <Route path="/results" element={<Results />} />
                    <Route path="/plan" element={<PlanView />} />
                    <Route path="/history" element={<History />} />
                    <Route path="/about" element={<About />} />
                    <Route path="/market" element={<Market />} />
                    <Route path="/market/:id" element={<MarketDetail />} />
                    <Route path="/login" element={<Login />} />
                    <Route path="/forgot-password" element={<ForgotPassword />} />
                    <Route path="/reset-password" element={<ResetPassword />} />
                    <Route path="/register" element={<Register />} />
                    <Route path="/impact" element={<Impact />} />
                    <Route
                      path="/account"
                      element={
                        <ProtectedRoute>
                          <Account />
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="/my-listings"
                      element={
                        <ProtectedRoute>
                          <RoleRoute allowedRoles={['citizen', 'admin']}>
                            <MyListings />
                          </RoleRoute>
                        </ProtectedRoute>
                      }
                    />
                    <Route
                      path="/partner"
                      element={
                        <RoleRoute allowedRoles={['partner']}>
                          <PartnerDashboard />
                        </RoleRoute>
                      }
                    />
                    <Route path="*" element={<Navigate to="/" replace />} />
                  </Routes>
                </ErrorBoundary>
              </main>
              <ToastContainer />
            </div>
          </BrowserRouter>
        </AppProvider>
      </AuthProvider>
    </ToastProvider>
  );
}

export default App;
