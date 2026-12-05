import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { AppProvider } from './context/AppContext';
import { History } from './pages/History';
import { PlanView } from './pages/PlanView';
import { Profile } from './pages/Profile';
import { Results } from './pages/Results';
import { Upload } from './pages/Upload';

/** Application shell with shared state provider, top navbar, and client-side routes. */
function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <div className="min-h-screen bg-stone-50 text-stone-900">
          <Navbar />
          <main className="mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-8">
            <Routes>
              <Route path="/" element={<Upload />} />
              <Route path="/profile" element={<Profile />} />
              <Route path="/results" element={<Results />} />
              <Route path="/plan" element={<PlanView />} />
              <Route path="/history" element={<History />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
        </div>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;
