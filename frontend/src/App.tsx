import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Navbar } from './components/Navbar';
import { ToastContainer } from './components/ToastContainer';
import { AppProvider } from './context/AppContext';
import { ToastProvider } from './context/ToastContext';
import { About } from './pages/About';
import { History } from './pages/History';
import { PlanView } from './pages/PlanView';
import { Profile } from './pages/Profile';
import { Results } from './pages/Results';
import { Upload } from './pages/Upload';

/** Application shell with shared state provider, toast notifications, and client-side routes. */
function App() {
  return (
    <ToastProvider>
      <AppProvider>
        <BrowserRouter>
          <div className="min-h-screen bg-stone-50 text-stone-900">
            <Navbar />
            <main className="mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-8">
              <ErrorBoundary>
                <Routes>
                  <Route path="/" element={<Upload />} />
                  <Route path="/profile" element={<Profile />} />
                  <Route path="/results" element={<Results />} />
                  <Route path="/plan" element={<PlanView />} />
                  <Route path="/history" element={<History />} />
                  <Route path="/about" element={<About />} />
                  <Route path="*" element={<Navigate to="/" replace />} />
                </Routes>
              </ErrorBoundary>
            </main>
            <ToastContainer />
          </div>
        </BrowserRouter>
      </AppProvider>
    </ToastProvider>
  );
}

export default App;
