import React, { createContext, useContext, useState, useEffect, useMemo } from 'react';
import { 
  BrowserRouter, Routes, Route, Link, useNavigate, Navigate, useLocation 
} from 'react-router-dom';
import axios from 'axios';
import { 
  QueryClient, QueryClientProvider, useQuery, useMutation, useQueryClient 
} from '@tanstack/react-query';
import { 
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend 
} from 'recharts';
import {
  LayoutDashboard, Layers, Activity, Cpu, Play, Pause, Trash, Plus, RefreshCw, 
  User, LogOut, Moon, Sun, Clock, Settings, AlertCircle, CheckCircle2, XCircle, 
  Terminal, ArrowRight, Network, Database, ChevronRight, Search, FileText, Filter, ListCollapse
} from 'lucide-react';

// Create TanStack Query Client
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchInterval: 3000, // Auto refetch every 3 seconds for live dashboard updates!
      refetchOnWindowFocus: true,
    }
  }
});

// Configure Axios base URL
const API_BASE = 'http://localhost:8000';
const api = axios.create({
  baseURL: API_BASE,
});

// Auth Context
const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [token, setToken] = useState(localStorage.getItem('token'));
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (token) {
      localStorage.setItem('token', token);
      api.defaults.headers.common['Authorization'] = `Bearer ${token}`;
      // Fetch profile
      api.get('/me')
        .then(res => {
          setUser(res.data);
          setLoading(false);
        })
        .catch(err => {
          console.error(err);
          logout();
          setLoading(false);
        });
    } else {
      logout();
      setLoading(false);
    }
  }, [token]);

  const login = async (email, password) => {
    const formData = new URLSearchParams();
    formData.append('username', email);
    formData.append('password', password);
    const res = await api.post('/login', formData, {
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
    });
    setToken(res.data.access_token);
    return res.data;
  };

  const register = async (name, email, password) => {
    const res = await api.post('/register', { name, email, password });
    return res.data;
  };

  const logout = () => {
    localStorage.removeItem('token');
    delete api.defaults.headers.common['Authorization'];
    setToken(null);
    setUser(null);
  };

  const value = { token, user, loading, login, register, logout };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function useAuth() {
  return useContext(AuthContext);
}

// Protected Route Wrapper
function RequireAuth({ children }) {
  const auth = useAuth();
  const location = useLocation();

  if (auth.loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-900 text-white">
        <RefreshCw className="w-8 h-8 animate-spin text-brand-500" />
      </div>
    );
  }

  if (!auth.token) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return children;
}

// Main App Container
export default function App() {
  const [darkMode, setDarkMode] = useState(() => {
    const saved = localStorage.getItem('theme');
    return saved ? saved === 'dark' : true; // Default dark mode
  });

  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.add('dark');
      localStorage.setItem('theme', 'dark');
    } else {
      document.documentElement.classList.remove('dark');
      localStorage.setItem('theme', 'light');
    }
  }, [darkMode]);

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginView />} />
            <Route 
              path="/*" 
              element={
                <RequireAuth>
                  <SidebarLayout darkMode={darkMode} setDarkMode={setDarkMode}>
                    <Routes>
                      <Route path="/" element={<DashboardView />} />
                      <Route path="/queues" element={<QueueView />} />
                      <Route path="/jobs" element={<JobView />} />
                      <Route path="/workers" element={<WorkerView />} />
                      <Route path="*" element={<Navigate to="/" />} />
                    </Routes>
                  </SidebarLayout>
                </RequireAuth>
              } 
            />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

// Layout Wrapper
function SidebarLayout({ children, darkMode, setDarkMode }) {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const menuItems = [
    { name: 'Dashboard', path: '/', icon: LayoutDashboard },
    { name: 'Queue Manager', path: '/queues', icon: Layers },
    { name: 'Job Explorer', path: '/jobs', icon: Activity },
    { name: 'Worker Monitor', path: '/workers', icon: Cpu },
  ];

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 dark:bg-slate-950">
      {/* Sidebar */}
      <aside className="w-64 glass-panel border-r border-slate-200 dark:border-slate-800 flex flex-col z-20">
        {/* Logo */}
        <div className="p-6 border-b border-slate-200 dark:border-slate-800 flex items-center gap-3">
          <div className="p-2 rounded-xl bg-brand-500 text-white shadow-lg shadow-brand-500/30">
            <Network className="w-6 h-6 animate-pulse" />
          </div>
          <div>
            <h1 className="font-extrabold text-xl bg-gradient-to-r from-brand-500 to-indigo-500 bg-clip-text text-transparent">
              ORCHESTRA
            </h1>
            <p className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">
              Job Scheduler
            </p>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-4 py-6 space-y-1 overflow-y-auto">
          {menuItems.map(item => {
            const active = location.pathname === item.path;
            const Icon = item.icon;
            return (
              <Link
                key={item.name}
                to={item.path}
                className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-semibold transition-all duration-200 ${
                  active 
                    ? 'bg-brand-500 text-white shadow-md shadow-brand-500/20' 
                    : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-900 hover:text-slate-900 dark:hover:text-white'
                }`}
              >
                <Icon className={`w-5 h-5 ${active ? '' : 'text-slate-400'}`} />
                {item.name}
              </Link>
            );
          })}
        </nav>

        {/* Footer info / Profile */}
        <div className="p-4 border-t border-slate-200 dark:border-slate-800 space-y-4">
          {/* User profile */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-full bg-indigo-500 text-white flex items-center justify-center font-bold">
                {auth.user?.name[0]?.toUpperCase() || 'U'}
              </div>
              <div className="truncate w-32">
                <p className="text-xs font-bold text-slate-800 dark:text-slate-200 truncate">{auth.user?.name}</p>
                <p className="text-[10px] text-slate-400 truncate">{auth.user?.email}</p>
              </div>
            </div>
            
            {/* Logout button */}
            <button 
              onClick={() => { auth.logout(); navigate('/login'); }}
              className="p-2 rounded-lg text-slate-400 hover:text-red-500 hover:bg-red-500/10 transition-colors"
              title="Logout"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>

          {/* Theme toggler */}
          <button
            onClick={() => setDarkMode(!darkMode)}
            className="w-full flex items-center justify-between px-4 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 text-xs font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-900 transition-all"
          >
            <span className="flex items-center gap-2">
              {darkMode ? <Sun className="w-4 h-4 text-amber-500" /> : <Moon className="w-4 h-4 text-indigo-500" />}
              {darkMode ? 'Light Mode' : 'Dark Mode'}
            </span>
            <span className="text-[10px] text-slate-400">Theme</span>
          </button>
        </div>
      </aside>

      {/* Main Content Pane */}
      <main className="flex-1 overflow-y-auto relative bg-slate-50 dark:bg-slate-950 flex flex-col">
        {/* Header */}
        <header className="h-16 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between px-8 bg-white/50 dark:bg-slate-900/50 backdrop-blur-sm z-10 sticky top-0">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-500">
            <span>Scheduler API Status</span>
            <span className="flex h-2 w-2 relative">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
            </span>
          </div>
          <div className="flex items-center gap-4">
            <span className="text-xs text-slate-400">Database Connection:</span>
            <span className="text-xs bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 px-2.5 py-1 rounded-full font-bold uppercase tracking-wider">
              Healthy
            </span>
          </div>
        </header>

        {/* Content body */}
        <div className="flex-1 p-8">
          {children}
        </div>
      </main>
    </div>
  );
}

// Login View
function LoginView() {
  const auth = useAuth();
  const navigate = useNavigate();
  const location = useNavigate();
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (isRegister) {
        await auth.register(name, email, password);
        // Automate login
        await auth.login(email, password);
      } else {
        await auth.login(email, password);
      }
      navigate('/');
    } catch (err) {
      console.error(err);
      setError(err.response?.data?.detail || 'Authentication failed. Please verify credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center relative overflow-hidden bg-slate-950">
      {/* Background elements */}
      <div className="absolute inset-0 animated-bg opacity-30 z-0"></div>
      <div className="absolute w-[500px] h-[500px] rounded-full bg-brand-500/20 blur-[100px] -top-52 -left-52"></div>
      <div className="absolute w-[500px] h-[500px] rounded-full bg-indigo-500/10 blur-[100px] -bottom-52 -right-52"></div>

      <div className="w-full max-w-md p-8 glass-panel rounded-2xl shadow-2xl relative z-10 border border-slate-800">
        {/* Title */}
        <div className="text-center mb-8">
          <div className="inline-flex p-3 rounded-2xl bg-brand-500 text-white shadow-xl shadow-brand-500/35 mb-4">
            <Network className="w-8 h-8" />
          </div>
          <h2 className="text-2xl font-black tracking-tight text-white">
            {isRegister ? 'Create an Account' : 'Welcome to Orchestra'}
          </h2>
          <p className="text-sm text-slate-400 mt-2">
            {isRegister ? 'Sign up to build distributed queues.' : 'Log in to monitor async job scheduler.'}
          </p>
        </div>

        {error && (
          <div className="p-4 mb-6 rounded-xl bg-red-500/10 border border-red-500/20 text-xs text-red-400 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {isRegister && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-2 uppercase tracking-wide">Full Name</label>
              <input
                type="text"
                required
                value={name}
                onChange={e => setName(e.target.value)}
                className="w-full px-4 py-3 rounded-xl bg-slate-900/50 border border-slate-800 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 transition-all"
                placeholder="John Doe"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-2 uppercase tracking-wide">Email Address</label>
            <input
              type="email"
              required
              value={email}
              onChange={e => setEmail(e.target.value)}
              className="w-full px-4 py-3 rounded-xl bg-slate-900/50 border border-slate-800 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 transition-all"
              placeholder="name@company.com"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-2 uppercase tracking-wide">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={e => setPassword(e.target.value)}
              className="w-full px-4 py-3 rounded-xl bg-slate-900/50 border border-slate-800 text-white placeholder-slate-500 text-sm focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 transition-all"
              placeholder="••••••••"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3 rounded-xl bg-brand-500 hover:bg-brand-600 text-white font-semibold text-sm transition-all shadow-lg shadow-brand-500/30 flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {loading ? <RefreshCw className="w-4 h-4 animate-spin" /> : isRegister ? 'Register' : 'Sign In'}
            {!loading && <ChevronRight className="w-4 h-4" />}
          </button>
        </form>

        <div className="text-center mt-6">
          <button
            onClick={() => { setIsRegister(!isRegister); setError(null); }}
            className="text-xs font-bold text-brand-400 hover:text-brand-300 transition-colors"
          >
            {isRegister ? 'Already have an account? Sign In' : "Don't have an account? Register"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ----------------------------------------------------
// VIEW 1: DASHBOARD VIEW
// ----------------------------------------------------
function DashboardView() {
  const queryClient = useQueryClient();

  // Queries
  const { data: stats } = useQuery({ queryKey: ['stats'], queryFn: () => api.get('/stats').then(res => res.data) });
  const { data: throughput } = useQuery({ queryKey: ['throughput'], queryFn: () => api.get('/throughput').then(res => res.data) });
  const { data: queueHealth } = useQuery({ queryKey: ['queueHealth'], queryFn: () => api.get('/queue-health').then(res => res.data) });
  const { data: sysHealth } = useQuery({ queryKey: ['sysHealth'], queryFn: () => api.get('/system-health').then(res => res.data) });
  const { data: orgs } = useQuery({ queryKey: ['orgs'], queryFn: () => api.get('/organizations').then(res => res.data) });
  const { data: projects } = useQuery({ queryKey: ['projects'], queryFn: () => api.get('/projects').then(res => res.data) });
  const { data: queues } = useQuery({ queryKey: ['queues'], queryFn: () => api.get('/queues').then(res => res.data) });

  // Mutations
  const createOrgMutation = useMutation({
    mutationFn: (name) => api.post('/organizations', { name }),
    onSuccess: () => {
      queryClient.invalidateQueries(['orgs']);
      queryClient.invalidateQueries(['stats']);
    }
  });

  const createProjMutation = useMutation({
    mutationFn: ({ orgId, name, desc }) => api.post('/projects', { organization_id: orgId, name, description: desc }),
    onSuccess: () => {
      queryClient.invalidateQueries(['projects']);
    }
  });

  const enqueueJobMutation = useMutation({
    mutationFn: ({ queueId, payload, priority, cron, delay }) => {
      const data = {
        queue_id: queueId,
        payload: payload,
        priority: parseInt(priority)
      };
      if (cron) data.cron_expression = cron;
      if (delay) {
        const runAt = new Date(Date.now() + parseInt(delay) * 1000).toISOString();
        data.run_at = runAt;
      }
      return api.post('/jobs', data);
    },
    onSuccess: () => {
      queryClient.invalidateQueries(['stats']);
      queryClient.invalidateQueries(['queueHealth']);
    }
  });

  // State
  const [newOrgName, setNewOrgName] = useState('');
  const [newProjName, setNewProjName] = useState('');
  const [newProjOrg, setNewProjOrg] = useState('');
  const [quickJobQueue, setQuickJobQueue] = useState('');
  const [quickJobTask, setQuickJobTask] = useState('send_email');
  const [quickJobPriority, setQuickJobPriority] = useState('1');
  const [quickJobMode, setQuickJobMode] = useState('immediate'); // immediate, delayed, cron
  const [quickJobDelay, setQuickJobDelay] = useState('10'); // in seconds
  const [quickJobCron, setQuickJobCron] = useState('*/2 * * * *'); // every 2 mins

  const handleCreateOrg = (e) => {
    e.preventDefault();
    if (!newOrgName) return;
    createOrgMutation.mutate(newOrgName);
    setNewOrgName('');
  };

  const handleCreateProj = (e) => {
    e.preventDefault();
    if (!newProjName || !newProjOrg) return;
    createProjMutation.mutate({ orgId: parseInt(newProjOrg), name: newProjName, desc: 'Created via quick wizard' });
    setNewProjName('');
  };

  const handleQuickEnqueue = (e) => {
    e.preventDefault();
    if (!quickJobQueue) return;
    
    let payload = { task_name: quickJobTask };
    if (quickJobTask === 'send_email') {
      payload.email = 'intern@production-code.com';
      payload.subject = 'Production Internship Assignment';
    } else if (quickJobTask === 'sync_data') {
      payload.source = 'PostgreSQL-Direct';
      payload.records_count = 250;
    } else if (quickJobTask === 'test_long_running') {
      payload.duration = 8;
    }

    enqueueJobMutation.mutate({
      queueId: parseInt(quickJobQueue),
      payload: payload,
      priority: quickJobPriority,
      cron: quickJobMode === 'cron' ? quickJobCron : null,
      delay: quickJobMode === 'delayed' ? quickJobDelay : null,
    });
  };

  return (
    <div className="space-y-8">
      {/* Dynamic Greeting */}
      <div>
        <h2 className="text-3xl font-black tracking-tight text-slate-800 dark:text-white">Dashboard Overview</h2>
        <p className="text-sm text-slate-500 mt-1">Real-time throughput metrics, queue status trackers, and system health.</p>
      </div>

      {/* Initialize helper alert if user has no orgs or projects */}
      {(!orgs || orgs.length === 0) && (
        <div className="p-6 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-amber-500 text-white">
              <AlertCircle className="w-6 h-6" />
            </div>
            <div>
              <h4 className="font-bold text-amber-800 dark:text-amber-300">Get Started: Configure your project!</h4>
              <p className="text-xs text-amber-700/80 dark:text-amber-400/80 mt-0.5">
                To launch jobs, you first need to create an Organization, add a Project, and configure at least one Queue. Use the wizards below.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* KPI Stats Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-6 gap-6">
        {[
          { label: 'Total Jobs Enqueued', value: stats?.total_jobs ?? 0, color: 'text-blue-500', bg: 'bg-blue-500/10', border: 'border-blue-500/20' },
          { label: 'Active Jobs', value: stats?.running_jobs ?? 0, color: 'text-indigo-500', bg: 'bg-indigo-500/10', border: 'border-indigo-500/20', animate: true },
          { label: 'Queued Waiting', value: stats?.queued_jobs ?? 0, color: 'text-amber-500', bg: 'bg-amber-500/10', border: 'border-amber-500/20' },
          { label: 'Successful Runs', value: stats?.completed_jobs ?? 0, color: 'text-emerald-500', bg: 'bg-emerald-500/10', border: 'border-emerald-500/20' },
          { label: 'Failed Executions', value: stats?.failed_jobs ?? 0, color: 'text-rose-500', bg: 'bg-rose-500/10', border: 'border-rose-500/20' },
          { label: 'Dead Letter (DLQ)', value: stats?.dlq_count ?? 0, color: 'text-red-600 dark:text-red-400', bg: 'bg-red-500/10', border: 'border-red-500/20' },
        ].map((card, i) => (
          <div key={i} className={`p-5 rounded-2xl glass-panel border ${card.border} flex flex-col justify-between hover-scale shadow-sm`}>
            <span className="text-[10px] uppercase font-extrabold tracking-wider text-slate-500">{card.label}</span>
            <div className="flex items-center justify-between mt-3">
              <span className={`text-3xl font-black tracking-tight ${card.color}`}>
                {card.value}
              </span>
              {card.animate && card.value > 0 && (
                <span className="flex h-2 w-2 relative">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-indigo-500"></span>
                </span>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* Middle Row: Graphs and System Status */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Chart */}
        <div className="lg:col-span-2 p-6 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800 flex flex-col">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h3 className="font-bold text-slate-800 dark:text-white">Throughput Analytics</h3>
              <p className="text-xs text-slate-500 mt-0.5">Successful vs Failed jobs executed per minute (past 15m).</p>
            </div>
            <div className="flex items-center gap-1 text-[10px] bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-full px-2.5 py-1 text-slate-400 font-bold uppercase tracking-wider">
              <Clock className="w-3.5 h-3.5" />
              Live Updates
            </div>
          </div>
          <div className="h-72 w-full">
            {throughput && throughput.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={throughput} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <defs>
                    <linearGradient id="colorSuccess" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.2}/>
                      <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                    </linearGradient>
                    <linearGradient id="colorFailure" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.2}/>
                      <stop offset="95%" stopColor="#f43f5e" stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.1} />
                  <XAxis dataKey="timestamp" stroke="#64748b" fontSize={11} tickLine={false} />
                  <YAxis stroke="#64748b" fontSize={11} tickLine={false} allowDecimals={false} />
                  <Tooltip 
                    contentStyle={{ 
                      backgroundColor: 'rgba(15, 23, 42, 0.95)', 
                      borderColor: '#1e293b',
                      borderRadius: '12px',
                      color: 'white',
                      fontSize: '12px'
                    }}
                  />
                  <Legend verticalAlign="top" height={36} iconType="circle" />
                  <Area type="monotone" name="Successful" dataKey="completed" stroke="#10b981" strokeWidth={2.5} fillOpacity={1} fill="url(#colorSuccess)" />
                  <Area type="monotone" name="Failed" dataKey="failed" stroke="#f43f5e" strokeWidth={2.5} fillOpacity={1} fill="url(#colorFailure)" />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex flex-col items-center justify-center text-slate-400 space-y-2">
                <Activity className="w-8 h-8 opacity-40 animate-pulse text-indigo-500" />
                <p className="text-xs">Waiting for job executions to start graphing throughput...</p>
              </div>
            )}
          </div>
        </div>

        {/* System Health / Quick Config */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800 flex flex-col justify-between">
          <div>
            <h3 className="font-bold text-slate-800 dark:text-white">Infrastructure Resources</h3>
            <p className="text-xs text-slate-500 mt-0.5">Resource consumption metrics of the host node.</p>
          </div>

          <div className="space-y-4 my-6">
            {/* CPU */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span className="text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
                  <Cpu className="w-4 h-4 text-slate-400" /> CPU Load
                </span>
                <span className="text-slate-800 dark:text-white font-bold">{sysHealth?.cpu_percent ?? 0}%</span>
              </div>
              <div className="w-full bg-slate-200 dark:bg-slate-800 h-2 rounded-full overflow-hidden">
                <div 
                  className="bg-brand-500 h-full rounded-full transition-all duration-500" 
                  style={{ width: `${sysHealth?.cpu_percent ?? 0}%` }}
                ></div>
              </div>
            </div>

            {/* RAM */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span className="text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
                  <Database className="w-4 h-4 text-slate-400" /> Virtual Memory
                </span>
                <span className="text-slate-800 dark:text-white font-bold">{sysHealth?.memory_percent ?? 0}%</span>
              </div>
              <div className="w-full bg-slate-200 dark:bg-slate-800 h-2 rounded-full overflow-hidden">
                <div 
                  className="bg-indigo-500 h-full rounded-full transition-all duration-500" 
                  style={{ width: `${sysHealth?.memory_percent ?? 0}%` }}
                ></div>
              </div>
            </div>

            {/* Disk */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span className="text-slate-600 dark:text-slate-400 flex items-center gap-1.5">
                  <FileText className="w-4 h-4 text-slate-400" /> Hard Drive Storage
                </span>
                <span className="text-slate-800 dark:text-white font-bold">{sysHealth?.disk_percent ?? 0}%</span>
              </div>
              <div className="w-full bg-slate-200 dark:bg-slate-800 h-2 rounded-full overflow-hidden">
                <div 
                  className="bg-slate-500 h-full rounded-full transition-all duration-500" 
                  style={{ width: `${sysHealth?.disk_percent ?? 0}%` }}
                ></div>
              </div>
            </div>
          </div>

          <div className="pt-4 border-t border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs">
            <span className="text-slate-500">Active Node Workers:</span>
            <span className="font-bold text-slate-800 dark:text-white bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 px-2.5 py-1 rounded-lg">
              {stats?.active_workers ?? 0} processes online
            </span>
          </div>
        </div>
      </div>

      {/* Row 3: Live Quick Job Enqueue and Queue Progress */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Quick Wizards: Org/Project creation */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800 flex flex-col justify-between space-y-6">
          <div>
            <h3 className="font-bold text-slate-800 dark:text-white">Workspace Configuration</h3>
            <p className="text-xs text-slate-500 mt-0.5">Quickly provision organizations and projects.</p>
          </div>

          {/* Org form */}
          <form onSubmit={handleCreateOrg} className="space-y-2">
            <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider">New Organization</label>
            <div className="flex gap-2">
              <input
                type="text"
                required
                value={newOrgName}
                onChange={e => setNewOrgName(e.target.value)}
                placeholder="e.g. Acme Corp"
                className="flex-1 px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm focus:outline-none focus:border-brand-500 dark:text-white"
              />
              <button 
                type="submit" 
                className="px-3.5 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white font-bold text-xs shadow-md shadow-brand-500/10"
              >
                Create
              </button>
            </div>
          </form>

          {/* Project form */}
          <form onSubmit={handleCreateProj} className="space-y-2">
            <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider">New Project</label>
            <div className="space-y-2">
              <select
                required
                value={newProjOrg}
                onChange={e => setNewProjOrg(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm focus:outline-none focus:border-brand-500 dark:text-slate-300"
              >
                <option value="">Select Org...</option>
                {orgs?.map(o => <option key={o.id} value={o.id}>{o.name}</option>)}
              </select>
              <div className="flex gap-2">
                <input
                  type="text"
                  required
                  value={newProjName}
                  onChange={e => setNewProjName(e.target.value)}
                  placeholder="e.g. Email Campaign"
                  className="flex-1 px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm focus:outline-none focus:border-brand-500 dark:text-white"
                />
                <button 
                  type="submit" 
                  className="px-3.5 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white font-bold text-xs shadow-md shadow-brand-500/10"
                >
                  Create
                </button>
              </div>
            </div>
          </form>
        </div>

        {/* Quick Job Enqueuing */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800">
          <h3 className="font-bold text-slate-800 dark:text-white mb-1">Interactive Job Dispatcher</h3>
          <p className="text-xs text-slate-500 mb-4">Enqueue simulated production jobs to watch the worker claiming mechanism in action.</p>

          <form onSubmit={handleQuickEnqueue} className="space-y-3">
            <div>
              <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5">Target Queue</label>
              <select
                required
                value={quickJobQueue}
                onChange={e => setQuickJobQueue(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs focus:outline-none focus:border-brand-500 dark:text-slate-300"
              >
                <option value="">Choose Queue...</option>
                {queues?.map(q => <option key={q.id} value={q.id}>{q.name} (Limit {q.concurrency_limit})</option>)}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5">Task Executor</label>
                <select
                  value={quickJobTask}
                  onChange={e => setQuickJobTask(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs focus:outline-none focus:border-brand-500 dark:text-slate-300"
                >
                  <option value="send_email">Email Simulator</option>
                  <option value="sync_data">CRM Data Sync</option>
                  <option value="test_long_running">Long Running (8s)</option>
                  <option value="test_fail">Simulate Fail ❌</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5">Job Priority</label>
                <select
                  value={quickJobPriority}
                  onChange={e => setQuickJobPriority(e.target.value)}
                  className="w-full px-3 py-2.5 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs focus:outline-none focus:border-brand-500 dark:text-slate-300"
                >
                  <option value="1">Low Priority (1)</option>
                  <option value="5">Normal (5)</option>
                  <option value="10">High Priority (10)</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5">Dispatch Schedule</label>
              <div className="flex gap-4 mb-2">
                {['immediate', 'delayed', 'cron'].map(m => (
                  <label key={m} className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-400 capitalize cursor-pointer">
                    <input
                      type="radio"
                      name="job_mode"
                      value={m}
                      checked={quickJobMode === m}
                      onChange={e => setQuickJobMode(e.target.value)}
                      className="text-brand-500 focus:ring-0"
                    />
                    {m}
                  </label>
                ))}
              </div>

              {quickJobMode === 'delayed' && (
                <div className="flex items-center gap-2">
                  <input
                    type="number"
                    value={quickJobDelay}
                    onChange={e => setQuickJobDelay(e.target.value)}
                    className="w-20 px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-white"
                  />
                  <span className="text-xs text-slate-500">seconds delay before execution</span>
                </div>
              )}

              {quickJobMode === 'cron' && (
                <div className="space-y-1">
                  <input
                    type="text"
                    value={quickJobCron}
                    onChange={e => setQuickJobCron(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-white font-mono"
                  />
                  <p className="text-[10px] text-slate-500 font-mono">*/2 * * * * = Every 2 minutes</p>
                </div>
              )}
            </div>

            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-brand-500 hover:bg-brand-600 text-white font-bold text-xs shadow-md shadow-brand-500/20 flex items-center justify-center gap-1.5 mt-2"
            >
              <Plus className="w-4 h-4" /> Enqueue Job
            </button>
          </form>
        </div>

        {/* Live Queue Health */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800 flex flex-col justify-between">
          <div>
            <h3 className="font-bold text-slate-800 dark:text-white">Active Queue Backlogs</h3>
            <p className="text-xs text-slate-500 mt-0.5">Real-time indicators of queue status and running count.</p>
          </div>

          <div className="space-y-4 my-6 overflow-y-auto max-h-56 pr-1">
            {queueHealth && queueHealth.length > 0 ? (
              queueHealth.map(qh => (
                <div key={qh.queue_id} className="p-3.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-white/20 dark:bg-slate-900/20 flex items-center justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-slate-800 dark:text-slate-200">{qh.queue_name}</span>
                      {qh.paused ? (
                        <span className="text-[9px] bg-amber-500/10 text-amber-500 px-1.5 py-0.5 rounded font-extrabold uppercase">Paused</span>
                      ) : (
                        <span className="text-[9px] bg-emerald-500/10 text-emerald-500 px-1.5 py-0.5 rounded font-extrabold uppercase">Running</span>
                      )}
                    </div>
                    <div className="flex gap-3 text-[10px] text-slate-400 mt-1">
                      <span>Waiting: <strong className="text-slate-600 dark:text-slate-200">{qh.length}</strong></span>
                      <span>Processing: <strong className="text-indigo-500">{qh.active_jobs}</strong></span>
                    </div>
                  </div>
                  <div className="flex flex-col items-end">
                    <span className="text-[10px] text-slate-500 font-semibold uppercase">Failed Runs</span>
                    <span className="font-bold text-rose-500 text-xs">{qh.failed_jobs}</span>
                  </div>
                </div>
              ))
            ) : (
              <div className="text-center py-8 text-slate-500 text-xs">
                No active queues found. Setup a queue to monitor health!
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// ----------------------------------------------------
// VIEW 2: QUEUE MANAGEMENT VIEW
// ----------------------------------------------------
function QueueView() {
  const queryClient = useQueryClient();

  // Queries
  const { data: queues } = useQuery({ queryKey: ['queues'], queryFn: () => api.get('/queues').then(res => res.data) });
  const { data: policies } = useQuery({ queryKey: ['policies'], queryFn: () => api.get('/retry-policies').then(res => res.data) });
  const { data: projects } = useQuery({ queryKey: ['projects'], queryFn: () => api.get('/projects').then(res => res.data) });

  // Mutations
  const createQueueMutation = useMutation({
    mutationFn: (data) => api.post('/queues', data),
    onSuccess: () => {
      queryClient.invalidateQueries(['queues']);
    }
  });

  const pauseMutation = useMutation({
    mutationFn: (id) => api.post(`/queues/${id}/pause`),
    onSuccess: () => {
      queryClient.invalidateQueries(['queues']);
      queryClient.invalidateQueries(['queueHealth']);
    }
  });

  const resumeMutation = useMutation({
    mutationFn: (id) => api.post(`/queues/${id}/resume`),
    onSuccess: () => {
      queryClient.invalidateQueries(['queues']);
      queryClient.invalidateQueries(['queueHealth']);
    }
  });

  const deleteMutation = useMutation({
    mutationFn: (id) => api.delete(`/queues/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries(['queues']);
      queryClient.invalidateQueries(['queueHealth']);
    }
  });

  const createPolicyMutation = useMutation({
    mutationFn: (data) => api.post('/retry-policies', data),
    onSuccess: () => {
      queryClient.invalidateQueries(['policies']);
    }
  });

  // State
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [qName, setQName] = useState('');
  const [qProj, setQProj] = useState('');
  const [qPriority, setQPriority] = useState('1');
  const [qLimit, setQLimit] = useState('5');
  const [qPolicy, setQPolicy] = useState('');

  const [showPolicyModal, setShowPolicyModal] = useState(false);
  const [pStrategy, setPStrategy] = useState('fixed');
  const [pRetries, setPRetries] = useState('3');
  const [pDelay, setPDelay] = useState('5');
  const [pMult, setPMult] = useState('2.0');

  const handleCreateQueue = (e) => {
    e.preventDefault();
    createQueueMutation.mutate({
      project_id: parseInt(qProj),
      name: qName,
      priority: parseInt(qPriority),
      concurrency_limit: parseInt(qLimit),
      retry_policy_id: qPolicy ? parseInt(qPolicy) : null
    });
    setQName('');
    setShowCreateModal(false);
  };

  const handleCreatePolicy = (e) => {
    e.preventDefault();
    createPolicyMutation.mutate({
      strategy: pStrategy,
      max_retries: parseInt(pRetries),
      delay: parseInt(pDelay),
      multiplier: parseFloat(pMult)
    });
    setShowPolicyModal(false);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-3xl font-black tracking-tight text-slate-800 dark:text-white font-sans">Queue Management</h2>
          <p className="text-sm text-slate-500 mt-1">Provision scheduler queues, pause execution, or attach customized retry policies.</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => setShowPolicyModal(true)}
            className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 hover:bg-slate-100 dark:hover:bg-slate-900 text-xs font-bold text-slate-600 dark:text-slate-300 transition-colors"
          >
            Create Retry Policy
          </button>
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-4 py-2.5 rounded-xl bg-brand-500 hover:bg-brand-600 text-white text-xs font-bold shadow-lg shadow-brand-500/20 flex items-center gap-1.5"
          >
            <Plus className="w-4.5 h-4.5" /> Create Queue
          </button>
        </div>
      </div>

      {/* Queues List Card */}
      <div className="glass-panel border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-sm">
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 text-[10px] uppercase font-black tracking-wider text-slate-500">
              <th className="px-6 py-4">Queue Identifier</th>
              <th className="px-6 py-4">Routing Priority</th>
              <th className="px-6 py-4">Concurrency Capacity</th>
              <th className="px-6 py-4">Assigned Retry Policy</th>
              <th className="px-6 py-4">Scheduler Status</th>
              <th className="px-6 py-4 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800 text-sm">
            {queues && queues.length > 0 ? (
              queues.map(q => (
                <tr key={q.id} className="hover:bg-slate-100/50 dark:hover:bg-slate-900/20 transition-colors">
                  <td className="px-6 py-4 font-bold text-slate-800 dark:text-slate-100">{q.name}</td>
                  <td className="px-6 py-4 text-slate-500">{q.priority}</td>
                  <td className="px-6 py-4 font-semibold text-slate-600 dark:text-slate-300">{q.concurrency_limit} concurrent jobs</td>
                  <td className="px-6 py-4 text-slate-500 font-mono text-xs">
                    {q.retry_policy ? (
                      <span className="bg-indigo-500/10 text-indigo-500 px-2 py-1 rounded-lg">
                        {q.retry_policy.strategy} (max {q.retry_policy.max_retries})
                      </span>
                    ) : 'None'}
                  </td>
                  <td className="px-6 py-4">
                    {q.paused ? (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-amber-500/10 text-amber-500">
                        <Pause className="w-3.5 h-3.5" /> Paused
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold bg-emerald-500/10 text-emerald-500">
                        <Play className="w-3.5 h-3.5" /> Running
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-4 text-right">
                    <div className="flex items-center justify-end gap-2">
                      {q.paused ? (
                        <button
                          onClick={() => resumeMutation.mutate(q.id)}
                          className="p-1.5 rounded-lg text-emerald-500 hover:bg-emerald-500/10 transition-colors"
                          title="Resume"
                        >
                          <Play className="w-4.5 h-4.5" />
                        </button>
                      ) : (
                        <button
                          onClick={() => pauseMutation.mutate(q.id)}
                          className="p-1.5 rounded-lg text-amber-500 hover:bg-amber-500/10 transition-colors"
                          title="Pause"
                        >
                          <Pause className="w-4.5 h-4.5" />
                        </button>
                      )}
                      <button
                        onClick={() => { if(confirm('Delete Queue?')) deleteMutation.mutate(q.id); }}
                        className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-500/10 transition-colors"
                        title="Delete"
                      >
                        <Trash className="w-4.5 h-4.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan="6" className="text-center py-12 text-slate-500">
                  No active queues found. Setup a queue to start enqueuing jobs!
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Modal: Create Queue */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="w-full max-w-md p-6 glass-panel rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl animate-scaleIn">
            <h3 className="text-lg font-bold text-slate-800 dark:text-white mb-1">Create Queue</h3>
            <p className="text-xs text-slate-500 mb-4">Set up a new target queue for your jobs.</p>
            
            <form onSubmit={handleCreateQueue} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Project</label>
                <select
                  required
                  value={qProj}
                  onChange={e => setQProj(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm text-slate-800 dark:text-slate-300"
                >
                  <option value="">Select Project...</option>
                  {projects?.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Queue Name</label>
                <input
                  type="text"
                  required
                  value={qName}
                  onChange={e => setQName(e.target.value)}
                  placeholder="e.g. email-delivery-queue"
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm dark:text-white"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Routing Priority</label>
                  <input
                    type="number"
                    required
                    value={qPriority}
                    onChange={e => setQPriority(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Concurrency Limit</label>
                  <input
                    type="number"
                    required
                    value={qLimit}
                    onChange={e => setQLimit(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm dark:text-white"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Retry Policy</label>
                <select
                  value={qPolicy}
                  onChange={e => setQPolicy(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm text-slate-800 dark:text-slate-300"
                >
                  <option value="">None</option>
                  {policies?.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.strategy} (Max Retries: {p.max_retries}, Delay: {p.delay}s)
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-900"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white font-bold text-xs shadow-md shadow-brand-500/10"
                >
                  Create Queue
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Create Retry Policy */}
      {showPolicyModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="w-full max-w-md p-6 glass-panel rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl animate-scaleIn">
            <h3 className="text-lg font-bold text-slate-800 dark:text-white mb-1">Create Retry Policy</h3>
            <p className="text-xs text-slate-500 mb-4">Define how enqueued jobs should retry on execution crash.</p>
            
            <form onSubmit={handleCreatePolicy} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Strategy</label>
                <select
                  value={pStrategy}
                  onChange={e => setPStrategy(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm text-slate-800 dark:text-slate-300"
                >
                  <option value="fixed">Fixed Delay</option>
                  <option value="linear">Linear Delay Increment</option>
                  <option value="exponential">Exponential Backoff</option>
                </select>
              </div>

              <div className="grid grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Max Retries</label>
                  <input
                    type="number"
                    required
                    value={pRetries}
                    onChange={e => setPRetries(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Base Delay (s)</label>
                  <input
                    type="number"
                    required
                    value={pDelay}
                    onChange={e => setPDelay(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm dark:text-white"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-500 dark:text-slate-400 mb-1.5">Multiplier</label>
                  <input
                    type="text"
                    required
                    disabled={pStrategy !== 'exponential'}
                    value={pMult}
                    onChange={e => setPMult(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm dark:text-white disabled:opacity-50"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowPolicyModal(false)}
                  className="px-4 py-2 rounded-xl border border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-900"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-xl bg-brand-500 hover:bg-brand-600 text-white font-bold text-xs shadow-md shadow-brand-500/10"
                >
                  Create Policy
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

// ----------------------------------------------------
// VIEW 3: JOB EXPLORER VIEW
// ----------------------------------------------------
function JobView() {
  const queryClient = useQueryClient();

  // Filter States
  const [filterStatus, setFilterStatus] = useState('');
  const [filterQueue, setFilterQueue] = useState('');
  const [filterWorker, setFilterWorker] = useState('');
  const [filterPriority, setFilterPriority] = useState('');

  // Timeline / Details State
  const [selectedJobId, setSelectedJobId] = useState(null);
  const [showTimeline, setShowTimeline] = useState(false);

  // Queries
  const { data: jobs } = useQuery({
    queryKey: ['jobs', filterStatus, filterQueue, filterWorker, filterPriority],
    queryFn: () => {
      let params = {};
      if (filterStatus) params.status = filterStatus;
      if (filterQueue) params.queue_id = filterQueue;
      if (filterWorker) params.worker_id = filterWorker;
      if (filterPriority) params.priority = filterPriority;
      return api.get('/jobs', { params }).then(res => res.data);
    }
  });

  const { data: jobDetails, refetch: refetchDetails } = useQuery({
    queryKey: ['jobDetails', selectedJobId],
    queryFn: () => api.get(`/jobs/${selectedJobId}`).then(res => res.data),
    enabled: !!selectedJobId,
    refetchInterval: 1500 // Refetch logs faster when modal is open
  });

  const { data: queues } = useQuery({ queryKey: ['queues'], queryFn: () => api.get('/queues').then(res => res.data) });
  const { data: workers } = useQuery({ queryKey: ['workers'], queryFn: () => api.get('/workers').then(res => res.data) });

  // Mutations
  const retryMutation = useMutation({
    mutationFn: (id) => api.post(`/jobs/${id}/retry`),
    onSuccess: () => {
      queryClient.invalidateQueries(['jobs']);
      queryClient.invalidateQueries(['stats']);
      if (selectedJobId) refetchDetails();
    }
  });

  const deleteMutation = useMutation({
    mutationFn: (id) => api.delete(`/jobs/${id}`),
    onSuccess: () => {
      queryClient.invalidateQueries(['jobs']);
      queryClient.invalidateQueries(['stats']);
    }
  });

  const handleOpenTimeline = (jobId) => {
    setSelectedJobId(jobId);
    setShowTimeline(true);
  };

  const getStatusBadgeClass = (status) => {
    switch (status) {
      case 'COMPLETED': return 'bg-emerald-500/10 text-emerald-500';
      case 'FAILED': return 'bg-rose-500/10 text-rose-500';
      case 'RUNNING': return 'bg-indigo-500/10 text-indigo-500';
      case 'CLAIMED': return 'bg-blue-500/10 text-blue-500';
      case 'QUEUED': return 'bg-amber-500/10 text-amber-500';
      case 'SCHEDULED': return 'bg-slate-500/10 text-slate-500';
      default: return 'bg-slate-200 text-slate-800';
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-3xl font-black tracking-tight text-slate-800 dark:text-white font-sans">Job Explorer</h2>
        <p className="text-sm text-slate-500 mt-1">Audit execution histories, query real-time execution logs, or trigger manual job retries.</p>
      </div>

      {/* Filter panel */}
      <div className="p-5 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800 grid grid-cols-1 sm:grid-cols-4 gap-4 shadow-sm">
        <div>
          <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5 flex items-center gap-1"><Filter className="w-3 h-3"/> Status</label>
          <select
            value={filterStatus}
            onChange={e => setFilterStatus(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-300 focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="QUEUED">Queued</option>
            <option value="RUNNING">Running</option>
            <option value="COMPLETED">Completed</option>
            <option value="FAILED">Failed</option>
          </select>
        </div>

        <div>
          <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5 flex items-center gap-1"><Layers className="w-3 h-3"/> Queue</label>
          <select
            value={filterQueue}
            onChange={e => setFilterQueue(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-300 focus:outline-none"
          >
            <option value="">All Queues</option>
            {queues?.map(q => <option key={q.id} value={q.id}>{q.name}</option>)}
          </select>
        </div>

        <div>
          <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5 flex items-center gap-1"><Cpu className="w-3 h-3"/> Worker Process</label>
          <select
            value={filterWorker}
            onChange={e => setFilterWorker(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-300 focus:outline-none"
          >
            <option value="">All Workers</option>
            {workers?.map(w => <option key={w.id} value={w.id}>{w.hostname}</option>)}
          </select>
        </div>

        <div>
          <label className="block text-[10px] font-extrabold uppercase text-slate-400 tracking-wider mb-1.5 flex items-center gap-1"><Settings className="w-3 h-3"/> Priority</label>
          <select
            value={filterPriority}
            onChange={e => setFilterPriority(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-xs text-slate-800 dark:text-slate-300 focus:outline-none"
          >
            <option value="">All Priorities</option>
            <option value="1">Low (1)</option>
            <option value="5">Normal (5)</option>
            <option value="10">High (10)</option>
          </select>
        </div>
      </div>

      {/* Jobs table */}
      <div className="glass-panel border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-sm">
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 text-[10px] uppercase font-black tracking-wider text-slate-500">
              <th className="px-6 py-4">Job ID</th>
              <th className="px-6 py-4">Task Name / Details</th>
              <th className="px-6 py-4">Priority</th>
              <th className="px-6 py-4">Status</th>
              <th className="px-6 py-4">Run Scheduled</th>
              <th className="px-6 py-4">Attempts</th>
              <th className="px-6 py-4 text-right">Monitoring</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800 text-xs sm:text-sm">
            {jobs && jobs.length > 0 ? (
              jobs.map(job => {
                const taskName = job.payload.task_name || (job.payload.url ? 'HTTP Webhook' : 'Unknown');
                return (
                  <tr key={job.id} className="hover:bg-slate-100/50 dark:hover:bg-slate-900/20 transition-colors">
                    <td className="px-6 py-4 font-mono font-bold text-slate-500">#{job.id}</td>
                    <td className="px-6 py-4">
                      <div>
                        <span className="font-semibold text-slate-800 dark:text-slate-200">{taskName}</span>
                        {job.cron_expression && (
                          <div className="text-[10px] text-slate-400 font-mono flex items-center gap-1 mt-0.5">
                            <Clock className="w-3 h-3" /> Cron: {job.cron_expression}
                          </div>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 text-slate-500 font-semibold">{job.priority}</td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider ${getStatusBadgeClass(job.status)}`}>
                        {job.status}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-400 text-xs">
                      {new Date(job.run_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 text-slate-500 font-semibold">
                      {job.retry_count}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => handleOpenTimeline(job.id)}
                          className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-800 hover:bg-brand-500/10 hover:text-brand-500 hover:border-brand-500/20 text-xs text-slate-600 dark:text-slate-400 transition-all font-bold flex items-center gap-1"
                        >
                          <Terminal className="w-3.5 h-3.5" /> Inspect Logs
                        </button>
                        {job.status === 'FAILED' && (
                          <button
                            onClick={() => retryMutation.mutate(job.id)}
                            className="p-1.5 rounded-lg text-emerald-500 hover:bg-emerald-500/10 transition-colors"
                            title="Retry now"
                          >
                            <RefreshCw className="w-4 h-4" />
                          </button>
                        )}
                        {job.status !== 'RUNNING' && job.status !== 'CLAIMED' && (
                          <button
                            onClick={() => { if(confirm('Cancel/Delete job?')) deleteMutation.mutate(job.id); }}
                            className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-500/10 transition-colors"
                            title="Cancel Job"
                          >
                            <Trash className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })
            ) : (
              <tr>
                <td colSpan="7" className="text-center py-12 text-slate-500">
                  No enqueued jobs found matching the filter parameters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Slide-out Terminal Logs Modal */}
      {showTimeline && selectedJobId && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-end">
          <div className="w-full max-w-2xl h-screen glass-panel border-l border-slate-200 dark:border-slate-800 shadow-2xl flex flex-col animate-slideLeft">
            {/* Modal Header */}
            <div className="p-6 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="font-extrabold text-slate-800 dark:text-white text-lg">Execution Log Terminal</h3>
                <p className="text-xs text-slate-400">Inspect full timeline stages and worker terminal stderr/stdout.</p>
              </div>
              <button
                onClick={() => { setShowTimeline(false); setSelectedJobId(null); }}
                className="p-2 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 transition-colors text-xs font-bold"
              >
                Close Drawer
              </button>
            </div>

            {/* Modal Scroll area */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {jobDetails ? (
                <>
                  {/* Timeline Stage */}
                  <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-4">
                    <h4 className="text-xs uppercase font-extrabold text-slate-500 tracking-wider">Lifecycle Progression</h4>
                    
                    <div className="flex items-center justify-between relative">
                      <div className="absolute left-6 right-6 top-4 border-t-2 border-slate-800 z-0"></div>
                      
                      {[
                        { name: 'Created', active: true, done: true },
                        { name: 'Queued', active: true, done: jobDetails.status !== 'SCHEDULED' },
                        { name: 'Running', active: ['RUNNING', 'CLAIMED', 'COMPLETED', 'FAILED'].includes(jobDetails.status), done: ['COMPLETED', 'FAILED'].includes(jobDetails.status) },
                        { name: 'Finished', active: ['COMPLETED', 'FAILED'].includes(jobDetails.status), done: ['COMPLETED', 'FAILED'].includes(jobDetails.status), failed: jobDetails.status === 'FAILED' }
                      ].map((step, idx) => (
                        <div key={idx} className="flex flex-col items-center z-10">
                          <div className={`w-8 h-8 rounded-full flex items-center justify-center font-bold text-xs ${
                            step.failed 
                              ? 'bg-rose-500 text-white' 
                              : step.done 
                                ? 'bg-emerald-500 text-white' 
                                : step.active 
                                  ? 'bg-indigo-500 text-white animate-pulse' 
                                  : 'bg-slate-800 text-slate-400'
                          }`}>
                            {idx + 1}
                          </div>
                          <span className="text-[10px] font-bold text-slate-400 mt-1">{step.name}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Metadata fields */}
                  <div className="grid grid-cols-2 gap-4 text-xs">
                    <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800">
                      <span className="text-slate-400 block mb-1">Queue Name</span>
                      <strong className="text-slate-800 dark:text-slate-200">Queue #{jobDetails.queue_id}</strong>
                    </div>
                    <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800">
                      <span className="text-slate-400 block mb-1">Assigned Worker</span>
                      <strong className="text-slate-800 dark:text-slate-200 truncate block font-mono">{jobDetails.worker_id || 'Waiting for Claim...'}</strong>
                    </div>
                  </div>

                  {/* Terminal stderr logs block */}
                  <div className="space-y-2">
                    <h4 className="text-xs uppercase font-extrabold text-slate-400 tracking-wider">Stdout/Stderr Stream Logs</h4>
                    
                    <div className="w-full bg-black rounded-xl p-4 font-mono text-xs text-green-400 border border-slate-800 min-h-64 max-h-[350px] overflow-y-auto scrollbar-thin">
                      {jobDetails.executions && jobDetails.executions.length > 0 ? (
                        jobDetails.executions.map((exec, idx) => (
                          <div key={exec.id} className="space-y-1 mb-4 border-b border-slate-900 pb-3 last:border-b-0 last:pb-0">
                            <div className="text-[10px] text-slate-500 font-bold uppercase tracking-wider mb-1">
                              Execution Run #{idx + 1} (Status: {exec.status})
                            </div>
                            {exec.logs && exec.logs.length > 0 ? (
                              exec.logs.map(log => (
                                <div key={log.id} className="flex gap-2.5">
                                  <span className="text-slate-600 font-semibold">{new Date(log.timestamp).toLocaleTimeString()}</span>
                                  <span className={log.log_level === 'ERROR' ? 'text-red-400' : log.log_level === 'WARNING' ? 'text-amber-400' : 'text-slate-300'}>
                                    [{log.log_level}] {log.message}
                                  </span>
                                </div>
                              ))
                            ) : (
                              <div className="text-slate-600">No stream logs written for this run yet.</div>
                            )}
                            {exec.error_message && (
                              <div className="text-red-400 bg-red-950/20 p-2 rounded mt-2 border border-red-900/30">
                                Traceback Error: {exec.error_message}
                              </div>
                            )}
                          </div>
                        ))
                      ) : (
                        <div className="text-slate-600">Waiting for claim execution... logs will stream here.</div>
                      )}
                    </div>
                  </div>
                </>
              ) : (
                <div className="h-full flex items-center justify-center">
                  <RefreshCw className="w-8 h-8 animate-spin text-brand-500" />
                </div>
              )}
            </div>

            {/* Modal Footer controls */}
            {jobDetails?.status === 'FAILED' && (
              <div className="p-4 border-t border-slate-200 dark:border-slate-800 flex gap-4 bg-slate-900">
                <button
                  onClick={() => retryMutation.mutate(jobDetails.id)}
                  className="w-full py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-600 text-white font-bold text-xs flex items-center justify-center gap-1.5"
                >
                  <RefreshCw className="w-4 h-4" /> Trigger Immediate Manual Retry
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// ----------------------------------------------------
// VIEW 4: WORKER MONITOR VIEW
// ----------------------------------------------------
function WorkerView() {
  // Queries
  const { data: workers } = useQuery({ queryKey: ['workers'], queryFn: () => api.get('/workers').then(res => res.data) });
  const { data: heartbeats } = useQuery({ queryKey: ['heartbeats'], queryFn: () => api.get('/workers/heartbeats').then(res => res.data) });

  const getWorkerStatusBadgeClass = (status) => {
    switch (status) {
      case 'ACTIVE': return 'bg-emerald-500/10 text-emerald-500';
      case 'DEAD': return 'bg-red-500/10 text-red-500 border border-red-500/20';
      case 'OFFLINE': return 'bg-slate-500/10 text-slate-500';
      default: return 'bg-slate-200 text-slate-800';
    }
  };

  const getRelativeTime = (isoString) => {
    const now = new Date();
    const then = new Date(isoString);
    const diff = Math.max(0, Math.floor((now - then) / 1000));
    
    if (diff < 5) return 'just now';
    if (diff < 60) return `${diff}s ago`;
    return `${Math.floor(diff / 60)}m ago`;
  };

  return (
    <div className="space-y-8">
      <div>
        <h2 className="text-3xl font-black tracking-tight text-slate-800 dark:text-white font-sans">Worker Monitor</h2>
        <p className="text-sm text-slate-500 mt-1">Audit active worker daemon node processes, trace thread heartbeats, and inspect workloads.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Workers List */}
        <div className="lg:col-span-2 space-y-6">
          <div className="glass-panel border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-sm">
            <div className="p-5 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50">
              <h3 className="font-bold text-slate-800 dark:text-white text-sm">Active Daemon Nodes</h3>
            </div>
            
            <table className="w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50/20 dark:bg-slate-900/20 text-[10px] uppercase font-black tracking-wider text-slate-500">
                  <th className="px-6 py-4">Worker Hostname ID</th>
                  <th className="px-6 py-4">Daemon Status</th>
                  <th className="px-6 py-4">Active Thread jobs</th>
                  <th className="px-6 py-4">Last Seen Heartbeat</th>
                  <th className="px-6 py-4">Started At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800 text-sm">
                {workers && workers.length > 0 ? (
                  workers.map(w => (
                    <tr key={w.id} className="hover:bg-slate-100/50 dark:hover:bg-slate-900/20 transition-colors">
                      <td className="px-6 py-4 font-mono font-bold text-slate-800 dark:text-slate-200 text-xs">
                        {w.id}
                      </td>
                      <td className="px-6 py-4">
                        <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wider ${getWorkerStatusBadgeClass(w.status)}`}>
                          {w.status}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-slate-600 dark:text-slate-400 font-semibold">
                        {w.current_jobs} threads busy
                      </td>
                      <td className="px-6 py-4 font-semibold text-xs text-slate-500">
                        {getRelativeTime(w.last_seen)}
                      </td>
                      <td className="px-6 py-4 text-xs text-slate-400">
                        {new Date(w.started_at).toLocaleTimeString()}
                      </td>
                    </tr>
                  ))
                ) : (
                  <tr>
                    <td colSpan="5" className="text-center py-12 text-slate-500">
                      No active workers connected. Run python app/workers/worker_manager.py to boot worker daemons!
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Heartbeats Stream Log */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-200 dark:border-slate-800 flex flex-col">
          <div className="mb-4">
            <h3 className="font-bold text-slate-800 dark:text-white text-sm">Heartbeat Log Stream</h3>
            <p className="text-xs text-slate-500 mt-0.5">Chronological record of raw daemon node pings.</p>
          </div>

          <div className="flex-1 w-full bg-black rounded-xl p-4 font-mono text-[11px] text-indigo-400 border border-slate-800 h-96 overflow-y-auto scrollbar-thin">
            {heartbeats && heartbeats.length > 0 ? (
              heartbeats.map(hb => (
                <div key={hb.id} className="flex gap-2 py-0.5">
                  <span className="text-slate-600">{new Date(hb.heartbeat_time).toLocaleTimeString()}</span>
                  <span className="text-slate-300">
                    Ping from <strong className="text-indigo-400 font-bold">{hb.worker_id.substring(0, 12)}...</strong> OK
                  </span>
                </div>
              ))
            ) : (
              <div className="text-slate-700 text-center pt-12">Listening for heartbeats pings...</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
