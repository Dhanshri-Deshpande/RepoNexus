import React, { useState, useEffect, useRef } from 'react';
import { Network as VisNetwork } from 'vis-network';
import { Network, FileText, Radar, Activity, Target, Flame, Bot, Send, Copy, Check, Download, Maximize2, Minimize2, X, ArrowRight, RefreshCw } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import MermaidChart from './components/MermaidChart';

const slugifyHeading = (children) => {
  const extractText = (node) => {
    if (typeof node === 'string' || typeof node === 'number') return String(node);
    if (Array.isArray(node)) return node.map(extractText).join('');
    if (React.isValidElement(node)) return extractText(node.props?.children);
    return '';
  };
  return extractText(children)
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-');
};

// Custom Cursor Component
const CustomCursor = () => {
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [isHovering, setIsHovering] = useState(false);
  const [isHidden, setIsHidden] = useState(false);

  useEffect(() => {
    const updatePosition = (e) => {
      setPosition({ x: e.clientX, y: e.clientY });
      
      // Check if hovering over clickable element or documentation text area
      const target = e.target;
      setIsHidden(Boolean(target?.closest?.('[data-docs-container]')));
      setIsHovering(
        window.getComputedStyle(target).cursor === 'pointer' || 
        target.tagName.toLowerCase() === 'button' ||
        target.tagName.toLowerCase() === 'input'
      );
    };

    window.addEventListener('mousemove', updatePosition);
    return () => window.removeEventListener('mousemove', updatePosition);
  }, []);

  if (isHidden) return null;

  return (
    <>
      <div 
        className={`fixed top-0 left-0 w-8 h-8 rounded-full border-2 border-brand-accent pointer-events-none z-[100] transition-transform duration-100 ease-out flex items-center justify-center ${isHovering ? 'scale-150 bg-brand-accent/20' : 'scale-100'}`}
        style={{ transform: `translate(${position.x - 16}px, ${position.y - 16}px)` }}
      />
      <div 
        className={`fixed top-0 left-0 w-2 h-2 rounded-full bg-brand-accent pointer-events-none z-[100] transition-transform duration-75 ${isHovering ? 'opacity-0' : 'opacity-100'}`}
        style={{ transform: `translate(${position.x - 4}px, ${position.y - 4}px)` }}
      />
    </>
  );
};

// History Tab Component
const HistoryTab = ({ setRepoUrl, setActiveTab, setRepoId, setHealthScore, setHealthStats, setHealthReport, setDocMarkdown }) => {
  const [repos, setRepos] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch('http://127.0.0.1:8000/repos')
      .then(res => res.json())
      .then(data => { setRepos(data); setLoading(false); })
      .catch(err => { console.error(err); setLoading(false); });
  }, []);

  const handleLoadHistory = async (r) => {
    setRepoId(r.id);
    setRepoUrl(r.github_url);
    setActiveTab('dashboard');
    
    // Fetch cached health score
    try {
      const healthRes = await fetch(`http://127.0.0.1:8000/health/${r.id}`);
      const healthData = await healthRes.json();
      if (healthData.overall_score !== undefined) {
        setHealthScore(healthData.overall_score);
        setHealthStats(healthData.stats);
        setHealthReport(healthData);
      }
    } catch(e) {}

    // Fetch cached docs
    try {
      const docRes = await fetch(`http://127.0.0.1:8000/generate-docs/${r.id}`);
      const docData = await docRes.json();
      if (docData.markdown) setDocMarkdown(docData.markdown);
    } catch(e) {}
  };

  const handleDelete = async (repoId) => {
    if (!window.confirm("Are you sure you want to delete this repository from your history?")) return;
    try {
      const res = await fetch(`http://127.0.0.1:8000/cleanup/${repoId}`, { method: 'DELETE' });
      if (res.ok) {
        setRepos(repos.filter(r => r.id !== repoId));
      }
    } catch(e) {
      console.error(e);
    }
  };

  if (loading) return <div className="text-white/60 text-center py-10">Loading history...</div>;
  if (repos.length === 0) return <div className="text-white/60 text-center py-10">No repositories analyzed yet.</div>;

  return (
    <div className="space-y-4">
      {repos.map(r => (
        <div key={r.id} className="flex justify-between items-center bg-black/40 p-4 rounded-lg border border-white/5 hover:border-brand-accent/50 transition-colors">
          <div>
            <h4 className="font-bold text-lg text-white">{r.github_url}</h4>
            <p className="text-sm text-white/50">Status: {r.status} | Commit: {r.commit_hash?.substring(0,7) || 'N/A'}</p>
          </div>
          <div className="flex gap-2">
            <button 
              onClick={() => handleLoadHistory(r)}
              className="px-4 py-2 bg-brand-muted hover:bg-brand-accent text-white hover:text-brand-dark rounded text-sm font-bold transition-colors"
            >
              View Details
            </button>
            <button 
              onClick={() => handleDelete(r.id)}
              className="px-4 py-2 bg-rose-500/20 hover:bg-rose-500 text-rose-500 hover:text-white border border-rose-500/50 rounded text-sm font-bold transition-colors"
            >
              Delete
            </button>
          </div>
        </div>
      ))}
    </div>
  );
};

const App = () => {
  const [activeTab, setActiveTab] = useState('home');
  const [repoUrl, setRepoUrl] = useState('');
  const [chatInput, setChatInput] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [isScanning, setIsScanning] = useState(false);
  const graphRef = useRef(null);
  const networkInstance = useRef(null);
  
  // Dashboard State
  const [repoId, setRepoId] = useState(null);
  const [healthScore, setHealthScore] = useState(0); 
  const [healthStats, setHealthStats] = useState(null);
  const [healthReport, setHealthReport] = useState(null);
  
  // Impact State
  const [impactInput, setImpactInput] = useState('');
  const [impactData, setImpactData] = useState(null);
  const [isAnalyzingImpact, setIsAnalyzingImpact] = useState(false);

  // Docs State
  const [docMarkdown, setDocMarkdown] = useState(null);
  const [isGeneratingDocs, setIsGeneratingDocs] = useState(false);
  const [isDocsExpanded, setIsDocsExpanded] = useState(false);
  const [docsCopied, setDocsCopied] = useState(false);

  // Graph State
  const [graphRefreshKey, setGraphRefreshKey] = useState(0);
  const forceGraphRefreshRef = useRef(false);
  const [graphError, setGraphError] = useState(null);
  const [isGraphLoading, setIsGraphLoading] = useState(false);
  const [selectedEdge, setSelectedEdge] = useState(null);

  // Load chat history from localStorage when repoId changes
  useEffect(() => {
    if (repoId) {
      const savedHistory = localStorage.getItem(`contexa_chat_${repoId}`);
      if (savedHistory) {
        const parsed = JSON.parse(savedHistory).filter(
          (m) =>
            m.text !== 'Initializing ChromaDB connection...' &&
            m.text !== 'System ready. Ask me anything about the repository architecture.' &&
            m.text !== 'Thinking...'
        );
        setChatHistory(parsed);
      } else {
        setChatHistory([]);
      }
    }
  }, [repoId]);

  // Save chat history to localStorage whenever it changes
  useEffect(() => {
    const cleanHistory = chatHistory.filter((m) => m.text !== 'Thinking...');
    if (repoId && cleanHistory.length > 0) {
      localStorage.setItem(`contexa_chat_${repoId}`, JSON.stringify(cleanHistory));
    }
  }, [chatHistory, repoId]);

  // Vis.js Graph Logic
  useEffect(() => {
    if (activeTab !== 'dashboard' || !repoId || !graphRef.current) {
      return;
    }

    let cancelled = false;
    const timer = setTimeout(async () => {
      setIsGraphLoading(true);
      setGraphError(null);
      setSelectedEdge(null);
      try {
        const shouldRefresh = forceGraphRefreshRef.current;
        forceGraphRefreshRef.current = false;
        const refreshParam = shouldRefresh ? '?refresh=true' : '';
        const res = await fetch(`http://127.0.0.1:8000/graph/${repoId}${refreshParam}`);
        const data = await res.json();

        if (cancelled || !graphRef.current) return;

        if (data.error) {
          setGraphError(data.error);
          return;
        }

        if (!data.nodes || data.nodes.length === 0) {
          setGraphError('No source file nodes found to visualize.');
          return;
        }

        if (networkInstance.current) {
          networkInstance.current.destroy();
          networkInstance.current = null;
        }

        const normalizedEdges = (data.edges || []).map((edge) => ({
          ...edge,
          id: edge.id || `${edge.from}->${edge.to}`,
        }));
        const graphPayload = {
          nodes: data.nodes,
          edges: normalizedEdges,
        };
        const nodeById = new Map((data.nodes || []).map((n) => [n.id, n]));
        const edgeById = new Map(normalizedEdges.map((e) => [e.id, e]));

        const baseNodes = {
          shape: 'box',
          margin: 10,
          borderWidth: 2,
          color: {
            background: '#09090b',
            border: '#10b981',
            highlight: { background: '#18181b', border: '#a7f3d0' },
          },
          font: { color: '#a7f3d0' },
        };
        const baseEdges = {
          color: { color: '#52525b', highlight: '#10b981', hover: '#34d399' },
          width: 1.5,
          hoverWidth: 1.5,
          selectionWidth: 2.5,
          arrows: { to: { enabled: true, scaleFactor: 0.7 } },
        };

        const hierarchicalOptions = {
          interaction: { hover: true, tooltipDelay: 150 },
          layout: {
            hierarchical: {
              enabled: true,
              direction: 'UD',
              sortMethod: 'directed',
              nodeSpacing: 150,
              levelSeparation: 150,
            },
          },
          edges: {
            ...baseEdges,
            smooth: { type: 'cubicBezier', forceDirection: 'vertical' },
          },
          nodes: baseNodes,
          physics: { enabled: false },
        };

        try {
          networkInstance.current = new VisNetwork(graphRef.current, graphPayload, hierarchicalOptions);
        } catch {
          // Fallback for cyclic dependency graphs where hierarchical directed sort fails
          networkInstance.current = new VisNetwork(graphRef.current, graphPayload, {
            interaction: { hover: true, tooltipDelay: 150 },
            layout: { hierarchical: false },
            edges: { ...baseEdges, smooth: true },
            nodes: baseNodes,
            physics: { enabled: true, stabilization: { iterations: 120 } },
          });
        }

        networkInstance.current.on('click', (params) => {
          if (params.edges && params.edges.length > 0 && (!params.nodes || params.nodes.length === 0)) {
            const edgeObj = edgeById.get(params.edges[0]);
            if (edgeObj) {
              const fromNode = nodeById.get(edgeObj.from);
              const toNode = nodeById.get(edgeObj.to);
              setSelectedEdge({
                ...edgeObj,
                sourcePath: (edgeObj.source_file || fromNode?.title || fromNode?.label || '').replace(/^repos[\\/]\d+[\\/]/, ''),
                targetPath: (edgeObj.target_file || toNode?.title || toNode?.label || '').replace(/^repos[\\/]\d+[\\/]/, ''),
              });
              return;
            }
          }
          setSelectedEdge(null);
        });

        setTimeout(() => {
          if (!cancelled && networkInstance.current) {
            networkInstance.current.fit();
          }
        }, 250);
      } catch (e) {
        if (!cancelled) {
          console.error('Failed to load graph:', e);
          setGraphError('Failed to load dependency graph.');
        }
      } finally {
        if (!cancelled) {
          setIsGraphLoading(false);
        }
      }
    }, 350);

    return () => {
      cancelled = true;
      clearTimeout(timer);
      if (networkInstance.current) {
        networkInstance.current.destroy();
        networkInstance.current = null;
      }
    };
  }, [activeTab, repoId, graphRefreshKey]);

  const [loadingStage, setLoadingStage] = useState('');
  
  const handleScan = async () => {
    if (!repoUrl) return;
    setIsScanning(true);
    setDocMarkdown(null);
    setImpactData(null);
    setSelectedEdge(null);
    setLoadingStage('Fetching metadata...');
    
    try {
      let urlToClone = repoUrl;
      if (!urlToClone.startsWith('http')) urlToClone = 'https://' + urlToClone;

      const analyzeRes = await fetch('http://127.0.0.1:8000/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ github_url: urlToClone })
      });
      
      const analyzeData = await analyzeRes.json();
      
      if (!analyzeRes.ok) throw new Error(analyzeData.detail || 'Failed to analyze repository');
      
      if (analyzeData.repo_id) {
        setRepoId(analyzeData.repo_id);
        setGraphRefreshKey((prev) => prev + 1);
        
        setLoadingStage('Computing risk score...');
        const healthRes = await fetch(`http://127.0.0.1:8000/health/${analyzeData.repo_id}`);
        const healthData = await healthRes.json();
        
        if (healthData.overall_score !== undefined) {
          setHealthScore(healthData.overall_score);
          setHealthStats(healthData.stats);
          setHealthReport(healthData);
        }
        
        setLoadingStage('Building Q&A index...');
        await new Promise(r => setTimeout(r, 600)); // smooth transition feel
        setLoadingStage('Inferring architecture...');
        await new Promise(r => setTimeout(r, 600)); 
      }
    } catch (err) {
      console.error(err);
      alert(`Error: ${err.message}`);
    } finally {
      setIsScanning(false);
      setLoadingStage('');
    }
  };

  const handleImpactAnalysis = async () => {
    if (!impactInput || !repoId) return;
    setIsAnalyzingImpact(true);
    
    try {
      const res = await fetch('http://127.0.0.1:8000/impact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_id: repoId, target_file: impactInput })
      });
      const data = await res.json();
      setImpactData(data);
    } catch (err) {
      alert(`Impact Error: ${err.message}`);
    } finally {
      setIsAnalyzingImpact(false);
    }
  };

  const handleGenerateDocs = async () => {
    if (!repoId) return;
    setIsGeneratingDocs(true);
    try {
      const res = await fetch(`http://127.0.0.1:8000/generate-docs/${repoId}?force=true`);
      const data = await res.json();
      if (data.markdown) {
        setDocMarkdown(data.markdown);
      } else {
        alert(data.error);
      }
    } catch (err) {
      alert('Error generating docs: ' + err.message);
    } finally {
      setIsGeneratingDocs(false);
    }
  };

  const handleCopyDocs = async () => {
    if (!docMarkdown) return;
    try {
      await navigator.clipboard.writeText(docMarkdown);
      setDocsCopied(true);
      setTimeout(() => setDocsCopied(false), 2000);
    } catch (err) {
      console.error('Copy failed:', err);
    }
  };

  const handleDownloadDocs = () => {
    if (!docMarkdown) return;
    const rawName = repoUrl ? repoUrl.trim().replace(/\/+$/, '').split('/').pop().replace(/\.git$/, '') : 'README';
    const blob = new Blob([docMarkdown], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${rawName || 'README'}.md`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const handleChat = async () => {
    if (!chatInput.trim() || !repoId) return;
    
    const userMsg = chatInput;
    const newHistory = [...chatHistory, { role: 'user', text: userMsg }];
    setChatHistory([...newHistory, { role: 'ai', text: 'Thinking...' }]);
    setChatInput('');

    try {
      const res = await fetch('http://127.0.0.1:8000/qa', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ repo_id: repoId, question: userMsg })
      });
      const data = await res.json();
      const answerText = (data.answer || '').trim();
      setChatHistory([...newHistory, { role: 'ai', text: answerText || data.error || 'No response returned from backend.' }]);
    } catch (err) {
      setChatHistory([...newHistory, { role: 'ai', text: "Error connecting to backend." }]);
    }
  };

  return (
    <div className="min-h-screen bg-brand-dark text-white font-sans selection:bg-brand-accent selection:text-brand-dark overflow-x-hidden relative">
      <CustomCursor />
      
      {/* Background Glow */}
      <motion.div 
        animate={{ scale: [1, 1.1, 1], opacity: [0.3, 0.5, 0.3] }}
        transition={{ duration: 8, repeat: Infinity, ease: "easeInOut" }}
        className="absolute w-[800px] h-[800px] bg-gradient-to-b from-brand-accent/20 to-transparent top-[-300px] left-1/2 -translate-x-1/2 rounded-full blur-3xl pointer-events-none"
      ></motion.div>

      {/* Navigation */}
      <nav className="fixed w-full z-50 bg-brand-dark/80 backdrop-blur-md border-b border-brand-light/10">
        <div className="max-w-7xl mx-auto px-6 py-4 flex justify-between items-center">
          <motion.div whileHover={{ scale: 1.05 }} className="flex items-center gap-2 cursor-pointer" onClick={() => setActiveTab('home')}>
            <motion.div animate={{ rotate: 360 }} transition={{ duration: 10, repeat: Infinity, ease: "linear" }}>
              <Network className="text-brand-accent" size={28} />
            </motion.div>
            <span className="text-xl font-bold tracking-tight">Repo<span className="text-brand-accent">Nexus</span></span>
          </motion.div>
          <div className="hidden md:flex space-x-8 text-sm font-medium text-white/80">
            <button onClick={() => setActiveTab('home')} className="hover:text-brand-accent transition text-white hover:-translate-y-0.5">Home</button>
            <button onClick={() => setActiveTab('dashboard')} className="hover:text-brand-accent transition text-white hover:-translate-y-0.5">Analyzer Dashboard</button>
            <button onClick={() => setActiveTab('history')} className="hover:text-brand-accent transition text-white hover:-translate-y-0.5">My Analyzed Repos</button>
          </div>
          <motion.button 
            whileHover={{ scale: 1.05, boxShadow: "0px 0px 20px rgba(16,185,129,0.5)" }}
            onClick={() => setActiveTab('dashboard')} 
            className="bg-brand-accent hover:bg-white text-brand-dark px-5 py-2.5 rounded-lg text-sm font-bold shadow-lg shadow-brand-accent/30 transition-colors"
          >
            Launch Analyzer
          </motion.button>
        </div>
      </nav>

      {/* --- HOME PAGE --- */}
      <AnimatePresence mode="wait">
      {activeTab === 'home' && (
        <motion.div 
          key="home"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -20 }}
          transition={{ duration: 0.5 }}
          className="pt-32 pb-20 relative z-10"
        >
          <main className="max-w-7xl mx-auto px-6 text-center mt-12 mb-24">
            <motion.div 
              initial={{ scale: 0.9 }} animate={{ scale: 1 }}
              className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-brand-accent/10 border border-brand-accent/30 text-brand-accent text-xs font-semibold uppercase tracking-wide mb-6"
            >
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-brand-accent opacity-75"></span>
                <span className="relative inline-flex rounded-full h-2 w-2 bg-brand-accent"></span>
              </span>
              Live Intelligence Engine Active
            </motion.div>
            
            <h1 className="text-5xl md:text-7xl font-extrabold tracking-tight mb-8 text-white drop-shadow-lg">
              Understand your codebase <br />
              <motion.span 
                animate={{ backgroundPosition: ["0% 50%", "100% 50%", "0% 50%"] }}
                transition={{ duration: 5, repeat: Infinity, ease: "linear" }}
                className="text-brand-accent bg-clip-text text-transparent bg-[length:200%_auto] bg-gradient-to-r from-brand-accent via-blue-400 to-brand-accent"
              >
                in milliseconds.
              </motion.span>
            </h1>
            
            <p className="text-lg md:text-xl text-white/80 max-w-3xl mx-auto mb-10 leading-relaxed">
              An AI-powered repository intelligence platform that maps dependencies, predicts the impact of your changes, detects Git historical risk hotspots, and lets you chat with your code.
            </p>
            
            <motion.button 
              whileHover={{ scale: 1.05, boxShadow: "0px 0px 40px rgba(114,203,216,0.6)" }}
              whileTap={{ scale: 0.95 }}
              onClick={() => setActiveTab('dashboard')} 
              className="px-8 py-4 bg-brand-accent text-brand-dark rounded-xl text-lg font-bold shadow-[0_0_20px_rgba(114,203,216,0.4)] transition-colors hover:bg-white"
            >
              Start Analyzing
            </motion.button>
          </main>
        </motion.div>
      )}

      {/* --- DASHBOARD PAGE --- */}
      {activeTab === 'dashboard' && (
        <motion.div 
          key="dashboard"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="pt-28 pb-10 min-h-screen relative z-10"
        >
          <div className="max-w-7xl mx-auto px-6">
            
            {/* Header */}
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-4">
              <div>
                <h2 className="text-3xl font-bold text-white flex items-center gap-2">
                  <motion.div animate={{ scale: [1, 1.2, 1] }} transition={{ duration: 2, repeat: Infinity }}><Radar className="text-brand-accent"/></motion.div> 
                  Intelligence Dashboard
                </h2>
                <p className="text-white/80 mt-1">{repoId ? `Analyzing Repo #${repoId}` : 'No repository scanned yet.'}</p>
              </div>
              <div className="flex space-x-3 w-full md:w-auto">
                <input 
                  type="text" 
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  placeholder="Paste GitHub URL..." 
                  className="flex-1 md:w-64 px-4 py-2 rounded-lg bg-brand-muted/30 border border-brand-muted focus:outline-none focus:border-brand-accent focus:ring-1 focus:ring-brand-accent text-sm text-white placeholder-white/50 transition-all hover:bg-brand-muted/40"
                />
                <motion.button 
                  whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}
                  onClick={handleScan} 
                  className="px-5 py-2 bg-brand-accent text-brand-dark hover:bg-white rounded-lg text-sm font-bold shadow-lg shadow-brand-accent/30 transition-colors"
                >
                  {isScanning ? loadingStage : 'Scan'}
                </motion.button>
              </div>
            </div>

            {/* Grid Layout containing all 5 Innovations */}
            <motion.div 
              variants={{ hidden: { opacity: 0 }, show: { opacity: 1, transition: { staggerChildren: 0.1 } } }}
              initial="hidden" animate="show"
              className="grid grid-cols-1 lg:grid-cols-4 gap-6"
            >
              
              {/* INNOVATION 4 & 2: Health Score & Git Hotspot Risk */}
              <motion.div variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0 } }} className="bg-brand-muted/20 hover:bg-brand-muted/30 transition-colors backdrop-blur-md p-6 rounded-xl flex flex-col items-center border border-brand-light/10 col-span-1 shadow-lg hover:border-brand-accent/50 group">
                <h3 className="text-lg font-bold mb-4 w-full flex items-center gap-2">
                  <Activity className="text-brand-accent group-hover:animate-bounce" size={18}/> Codebase Health
                </h3>
                
                <motion.div 
                  whileHover={{ scale: 1.1, rotate: 180 }} transition={{ duration: 0.5 }}
                  className="relative w-[140px] h-[140px] rounded-full flex items-center justify-center text-4xl font-bold shadow-[0_0_30px_rgba(114,203,216,0.3)] mb-6" 
                  style={{ background: `conic-gradient(#72cbd8 ${healthScore}%, #5a79a1 0)` }}
                >
                  <motion.div whileHover={{ rotate: -180 }} className="w-[120px] h-[120px] rounded-full bg-brand-dark flex flex-col items-center justify-center text-white">
                    <span>{healthScore || '?'}</span>
                    <span className="text-xs font-normal text-white/50 mt-1">Score</span>
                  </motion.div>
                </motion.div>

                <div className="w-full space-y-4 border-t border-white/10 pt-4">
                  <h4 className="text-sm font-bold flex items-center text-rose-400 gap-1"><Flame size={14}/> Risk Breakdown</h4>
                  
                  {healthReport?.breakdown && Object.entries(healthReport.breakdown).map(([category, score]) => (
                    <div key={category} className="mb-2">
                      <div className="flex justify-between text-xs text-white/70 mb-1">
                        <span>{category}</span>
                        <span className="font-mono">{score}/100</span>
                      </div>
                      <div className="w-full bg-black/40 rounded-full h-1.5 overflow-hidden">
                        <motion.div 
                          initial={{ width: 0 }}
                          animate={{ width: `${score}%` }}
                          transition={{ duration: 1, ease: "easeOut" }}
                          className={`h-1.5 rounded-full ${score < 50 ? 'bg-rose-500' : score < 80 ? 'bg-yellow-400' : 'bg-brand-accent'}`}
                        />
                      </div>
                    </div>
                  ))}

                  <div className="flex justify-between items-center bg-black/20 p-2 rounded mt-2">
                    <span className="text-xs text-white/70">Total Dependencies</span>
                    <span className="font-mono font-bold text-brand-accent">{healthStats?.total_dependencies || 0}</span>
                  </div>
                </div>
              </motion.div>

              {/* INNOVATION 1: Network Graph */}
              <motion.div variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0 } }} className="bg-brand-muted/20 hover:bg-brand-muted/30 transition-colors backdrop-blur-md p-6 rounded-xl lg:col-span-3 flex flex-col border border-brand-light/10 shadow-lg group hover:border-brand-accent/50">
                <h3 className="text-lg font-bold mb-4 flex items-center text-white gap-2">
                  <motion.div animate={{ rotate: 360 }} transition={{ duration: 10, repeat: Infinity, ease: "linear" }}><Network className="text-brand-accent" size={20} /></motion.div>
                  Digital Twin Graph
                </h3>
                <div className="w-full h-[350px] bg-brand-dark/50 rounded-lg border border-brand-accent/20 overflow-hidden relative">
                  <div className="w-full h-full" ref={graphRef} />
                  {!repoId && (
                    <div className="absolute inset-0 flex items-center justify-center text-sm text-white/50 pointer-events-none">
                      Scan a repository to render its Digital Twin Graph.
                    </div>
                  )}
                  {isGraphLoading && (
                    <div className="absolute inset-0 flex items-center justify-center text-sm text-brand-accent bg-brand-dark/60 pointer-events-none">
                      Loading dependency graph...
                    </div>
                  )}
                  {graphError && !isGraphLoading && (
                    <div className="absolute inset-0 flex items-center justify-center text-sm text-rose-300 bg-brand-dark/70 px-4 text-center pointer-events-none">
                      {graphError}
                    </div>
                  )}
                </div>

                {repoId && !isGraphLoading && !graphError && (
                  selectedEdge ? (
                    <div className="mt-3 rounded-lg border border-brand-accent/40 bg-black/50 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <div className="flex items-center gap-1.5 font-mono text-white/90 truncate">
                          <span className="text-brand-accent">{selectedEdge.sourcePath}</span>
                          <ArrowRight size={13} className="text-white/50 shrink-0" />
                          <span className="text-emerald-300">{selectedEdge.targetPath}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => setSelectedEdge(null)}
                          className="text-white/50 hover:text-white p-0.5 rounded transition-colors"
                          aria-label="Close edge import details"
                        >
                          <X size={14} />
                        </button>
                      </div>
                      {selectedEdge.imports && selectedEdge.imports.length > 0 ? (
                        <div className="space-y-1.5 max-h-28 overflow-y-auto pr-1">
                          {selectedEdge.imports.map((imp, idx) => (
                            <div
                              key={idx}
                              className="flex items-start gap-2 rounded bg-brand-dark/90 border border-white/10 px-2.5 py-1.5 font-mono"
                            >
                              {imp.line ? (
                                <span className="text-[11px] text-brand-accent/80 shrink-0 select-none">
                                  L{imp.line}
                                </span>
                              ) : null}
                              <code className="text-emerald-200 break-all">{imp.statement}</code>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="flex items-center justify-between gap-2 text-white/60">
                          <span>Exact import statements are not cached for this older scan.</span>
                          <button
                            type="button"
                            onClick={() => {
                              forceGraphRefreshRef.current = true;
                              setGraphRefreshKey((prev) => prev + 1);
                            }}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-brand-accent/15 border border-brand-accent/40 text-brand-accent hover:bg-brand-accent/25 transition-colors shrink-0"
                          >
                            <RefreshCw size={12} />
                            Refresh Graph
                          </button>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="mt-2.5 text-xs text-white/50">
                      Tip: Click any dependency arrow in the graph to inspect the exact import statement that created it.
                    </p>
                  )
                )}
              </motion.div>

              {/* INNOVATION 3: Impact Analysis */}
              <motion.div variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0 } }} className="bg-brand-muted/20 hover:bg-brand-muted/30 transition-colors backdrop-blur-md p-6 rounded-xl lg:col-span-1 border border-brand-light/10 shadow-lg group hover:border-brand-accent/50">
                <h3 className="text-lg font-bold mb-4 text-white flex items-center gap-2"><Target className="text-brand-accent group-hover:scale-125 transition-transform" size={18}/> Impact Predictor</h3>
                <p className="text-xs text-white/60 mb-4">Enter a filename to calculate its blast radius.</p>
                <div className="flex space-x-2 mb-4">
                  <input 
                    type="text" value={impactInput} onChange={(e) => setImpactInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleImpactAnalysis()}
                    placeholder="e.g. app.py" 
                    className="w-full px-3 py-2 rounded bg-brand-dark border border-brand-muted focus:border-brand-accent focus:ring-1 focus:ring-brand-accent text-sm"
                  />
                  <motion.button whileTap={{ scale: 0.9 }} onClick={handleImpactAnalysis} className="px-3 py-2 bg-brand-muted text-white hover:bg-brand-accent hover:text-brand-dark rounded text-sm font-bold transition-colors">
                    {isAnalyzingImpact ? '...' : 'Go'}
                  </motion.button>
                </div>

                <AnimatePresence>
                  {impactData && !impactData.error && (
                    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} className="bg-black/30 p-3 rounded text-sm overflow-hidden space-y-2">
                      <p className="text-xs text-white/60">Risk Level:</p>
                      <div className={`font-bold ${impactData.risk_level === 'HIGH' ? 'text-rose-400' : impactData.risk_level === 'MEDIUM' ? 'text-yellow-400' : 'text-brand-accent'}`}>
                        {impactData.risk_level} (Affects {impactData.affected_files?.length || 0} {impactData.affected_files?.length === 1 ? 'file' : 'files'})
                      </div>
                      {impactData.affected_files && impactData.affected_files.length > 0 ? (
                        <div className="pt-2 border-t border-white/10">
                          <p className="text-xs text-white/60 mb-1.5">Affected Files:</p>
                          <ul className="space-y-1 max-h-36 overflow-y-auto pr-1">
                            {impactData.affected_files.map((filePath, idx) => {
                              const displayPath = filePath.replace(/^repos[\\/]\d+[\\/]/, '');
                              return (
                                <li
                                  key={idx}
                                  title={displayPath}
                                  className="text-xs font-mono text-brand-light bg-brand-dark/80 border border-white/10 px-2 py-1 rounded truncate"
                                >
                                  {displayPath}
                                </li>
                              );
                            })}
                          </ul>
                        </div>
                      ) : (
                        <p className="text-xs text-white/50 pt-1">No dependent files affected.</p>
                      )}
                    </motion.div>
                  )}
                  {impactData && impactData.error && (
                    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} className="bg-rose-900/40 border border-rose-500/50 p-3 rounded text-sm overflow-hidden text-rose-300">
                      {impactData.error}
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>

              {/* INNOVATION 5: Chatbot */}
              <motion.div variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0 } }} className="bg-brand-muted/20 hover:bg-brand-muted/30 transition-colors backdrop-blur-md p-6 rounded-xl lg:col-span-3 border border-brand-light/10 shadow-lg group hover:border-brand-accent/50">
                <h3 className="text-lg font-bold mb-4 text-brand-accent flex items-center gap-2">
                  <motion.div whileHover={{ rotate: 20 }}><Bot size={20} /></motion.div>
                  AI Codebase Q&A
                </h3>
                
                <div className="bg-brand-dark/80 p-5 rounded-lg h-56 overflow-y-auto mb-4 border border-brand-muted/50 font-mono text-sm flex flex-col gap-2">
                  {chatHistory.map((msg, idx) => (
                    <motion.div initial={{ opacity: 0, x: msg.role === 'user' ? 20 : -20 }} animate={{ opacity: 1, x: 0 }} key={idx} className={`p-3 rounded my-1 ${msg.role === 'user' ? 'self-end bg-brand-muted/30 border border-brand-muted border-r-4 border-r-brand-accent' : 'self-start bg-black/40 border border-brand-muted/30 border-l-4 border-l-brand-accent'}`}>
                      <span className="text-xs font-bold text-brand-accent/70 mb-1 block uppercase tracking-wider">
                        {msg.role === 'user' ? 'You' : 'Aegis AI'}
                      </span>
                      <div className="text-white/90 text-sm markdown-chat">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={{
                              h3: ({node, ...props}) => <h3 className="text-brand-accent font-bold mt-2 mb-1" {...props}/>,
                              ul: ({node, ...props}) => <ul className="list-disc list-inside space-y-1 mb-2 ml-2" {...props}/>,
                              ol: ({node, ...props}) => <ol className="list-decimal list-inside space-y-1 mb-2 ml-2" {...props}/>,
                              li: ({node, ...props}) => <li className="text-white/80" {...props}/>,
                              p: ({node, ...props}) => <p className="mb-2 leading-relaxed" {...props}/>,
                              strong: ({node, ...props}) => <strong className="text-white font-bold" {...props}/>,
                              pre: ({node, ...props}) => <pre className="bg-black/60 border border-white/10 rounded p-3 overflow-x-auto my-2 text-xs text-white/90" {...props}/>,
                              code: ({node, className, children, ...props}) => {
                                  const isBlock = Boolean(className) || String(children).includes('\n');
                                  return isBlock
                                    ? <code className={`font-mono text-xs text-brand-light block ${className || ''}`} {...props}>{children}</code>
                                    : <code className="bg-black/40 px-1 rounded text-brand-accent font-mono text-xs" {...props}>{children}</code>;
                              }
                          }}
                        >
                          {msg.text}
                        </ReactMarkdown>
                      </div>
                    </motion.div>
                  ))}
                </div>

                <div className="flex space-x-3">
                  <input 
                    type="text" value={chatInput} onChange={(e) => setChatInput(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleChat()}
                    placeholder="Ask a question about the scanned repository..." 
                    className="flex-1 px-4 py-3 rounded-lg bg-brand-dark border border-brand-muted focus:outline-none focus:border-brand-accent focus:ring-1 focus:ring-brand-accent text-white text-sm placeholder-white/40 transition-shadow"
                  />
                  <motion.button whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }} onClick={handleChat} className="px-6 py-3 bg-brand-accent text-brand-dark hover:bg-white rounded-lg text-sm font-bold shadow-lg shadow-brand-accent/20 flex items-center transition-colors">
                    Query <Send size={16} className="ml-2" />
                  </motion.button>
                </div>
              </motion.div>

              {/* INNOVATION 6: Auto-Generate Architecture Documentation */}
              <motion.div variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0 } }} className="bg-brand-muted/20 hover:bg-brand-muted/30 transition-colors backdrop-blur-md p-6 rounded-xl lg:col-span-4 flex flex-col border border-brand-light/10 shadow-lg group hover:border-brand-accent/50">
                <div className="flex flex-wrap justify-between items-center gap-3 mb-4">
                    <h3 className="text-lg font-bold flex items-center text-white gap-2">
                    <FileText className="text-brand-accent group-hover:scale-110 transition-transform" size={20} /> AI Architecture Documentation
                    </h3>
                    <div className="flex flex-wrap items-center gap-2">
                        {docMarkdown && (
                            <>
                                <button
                                    type="button"
                                    onClick={handleCopyDocs}
                                    className="px-3 py-2 bg-black/40 hover:bg-black/70 text-white/90 border border-white/10 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
                                >
                                    {docsCopied ? <Check size={14} className="text-brand-accent" /> : <Copy size={14} />}
                                    {docsCopied ? 'Copied' : 'Copy'}
                                </button>
                                <button
                                    type="button"
                                    onClick={handleDownloadDocs}
                                    className="px-3 py-2 bg-black/40 hover:bg-black/70 text-white/90 border border-white/10 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
                                >
                                    <Download size={14} />
                                    Download .md
                                </button>
                                <button
                                    type="button"
                                    onClick={() => setIsDocsExpanded((prev) => !prev)}
                                    className="px-3 py-2 bg-black/40 hover:bg-black/70 text-white/90 border border-white/10 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer"
                                >
                                    {isDocsExpanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
                                    {isDocsExpanded ? 'Collapse' : 'Expand'}
                                </button>
                            </>
                        )}
                        <motion.button 
                            whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}
                            onClick={handleGenerateDocs} 
                            className="px-5 py-2 bg-brand-accent text-brand-dark hover:bg-white rounded-lg text-sm font-bold shadow-lg shadow-brand-accent/30 transition-colors cursor-pointer"
                        >
                            {isGeneratingDocs ? 'Generating...' : (docMarkdown ? 'Regenerate Docs' : 'Generate Docs')}
                        </motion.button>
                    </div>
                </div>
                
                {docMarkdown ? (
                    <div
                        data-docs-container
                        className={`bg-brand-dark/80 p-6 rounded-lg border border-brand-accent/20 text-white/90 text-sm cursor-auto select-text ${isDocsExpanded ? '' : 'overflow-y-auto max-h-[650px] scrollbar-thin scrollbar-thumb-brand-accent'}`}
                    >
                        <ReactMarkdown
                            remarkPlugins={[remarkGfm]}
                            components={{
                                h1: ({node, children, ...props}) => <h1 id={slugifyHeading(children)} className="text-2xl font-bold text-white mb-4 mt-2 border-b border-white/10 pb-2" {...props}>{children}</h1>,
                                h2: ({node, children, ...props}) => <h2 id={slugifyHeading(children)} className="text-xl font-bold text-brand-accent mt-8 mb-3 scroll-mt-4" {...props}>{children}</h2>,
                                h3: ({node, children, ...props}) => <h3 id={slugifyHeading(children)} className="text-lg font-semibold text-white mt-5 mb-2 scroll-mt-4" {...props}>{children}</h3>,
                                ul: ({node, ...props}) => <ul className="list-disc list-inside space-y-1.5 mb-4 ml-1" {...props}/>,
                                ol: ({node, ...props}) => <ol className="list-decimal list-inside space-y-1.5 mb-4 ml-1" {...props}/>,
                                li: ({node, ...props}) => <li className="text-white/85 leading-relaxed" {...props}/>,
                                p: ({node, ...props}) => <p className="mb-4 leading-relaxed text-white/90" {...props}/>,
                                blockquote: ({node, ...props}) => <blockquote className="border-l-2 border-brand-accent pl-4 italic text-white/75 my-4" {...props}/>,
                                a: ({node, href, children, ...props}) => {
                                    const isAnchor = href?.startsWith('#');
                                    return (
                                        <a
                                            href={href}
                                            className="text-brand-accent underline hover:text-white transition-colors"
                                            target={isAnchor ? undefined : '_blank'}
                                            rel={isAnchor ? undefined : 'noopener noreferrer'}
                                            {...props}
                                        >
                                            {children}
                                        </a>
                                    );
                                },
                                pre: ({node, children, ...props}) => {
                                    const firstChild = React.Children.toArray(children)[0];
                                    const className = firstChild?.props?.className || '';
                                    if (className.includes('language-mermaid')) {
                                        const chartText = String(firstChild.props.children || '').replace(/\n$/, '');
                                        return <MermaidChart chart={chartText} />;
                                    }
                                    return (
                                        <pre className="bg-black/60 border border-white/10 rounded-lg p-4 overflow-x-auto mb-4 text-xs font-mono text-white/90" {...props}>
                                            {children}
                                        </pre>
                                    );
                                },
                                code: ({node, className, children, ...props}) => {
                                    const isBlock = Boolean(className) || String(children).includes('\n');
                                    if (isBlock) {
                                        return (
                                            <code className={`font-mono text-xs text-brand-light block ${className || ''}`} {...props}>
                                                {children}
                                            </code>
                                        );
                                    }
                                    return (
                                        <code className="bg-black/50 px-1.5 py-0.5 rounded text-brand-accent font-mono text-xs" {...props}>
                                            {children}
                                        </code>
                                    );
                                },
                                table: ({node, ...props}) => (
                                    <div className="overflow-x-auto mb-4 rounded-lg border border-white/10">
                                        <table className="w-full text-left border-collapse text-sm" {...props}/>
                                    </div>
                                ),
                                thead: ({node, ...props}) => <thead className="bg-black/60 text-brand-accent border-b border-white/10" {...props}/>,
                                tr: ({node, ...props}) => <tr className="hover:bg-white/[0.02] transition-colors" {...props}/>,
                                th: ({node, ...props}) => <th className="px-4 py-2.5 font-semibold text-xs uppercase tracking-wider whitespace-nowrap" {...props}/>,
                                td: ({node, ...props}) => <td className="px-4 py-2.5 border-t border-white/5 text-white/85 align-top" {...props}/>
                            }}
                        >
                            {docMarkdown}
                        </ReactMarkdown>
                    </div>
                ) : (
                    <div className="flex-1 bg-brand-dark/30 rounded-lg border border-dashed border-brand-accent/20 min-h-[150px] flex items-center justify-center text-white/50">
                        Click Generate to analyze the AST and build a System Architecture Document.
                    </div>
                )}
              </motion.div>

            </motion.div>
          </div>
        </motion.div>
      )}
      
      {/* --- HISTORY PAGE --- */}
      {activeTab === 'history' && (
        <motion.div 
          key="history"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -20 }}
          className="pt-28 pb-10 min-h-screen relative z-10"
        >
          <div className="max-w-7xl mx-auto px-6">
            <h2 className="text-3xl font-bold text-white mb-6">My Analyzed Repos</h2>
            <div className="bg-brand-muted/20 border border-brand-light/10 rounded-xl p-6">
              <HistoryTab 
                setRepoUrl={setRepoUrl} 
                setActiveTab={setActiveTab} 
                setRepoId={setRepoId} 
                setHealthScore={setHealthScore}
                setHealthStats={setHealthStats}
                setHealthReport={setHealthReport}
                setDocMarkdown={setDocMarkdown}
              />
            </div>
          </div>
        </motion.div>
      )}
      </AnimatePresence>
    </div>
  );
};

export default App;
