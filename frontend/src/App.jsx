import React, { useState, useEffect, useRef } from 'react';
import './index.css';

function App() {
  const [task, setTask] = useState('');
  const [isRunning, setIsRunning] = useState(false);
  const [logs, setLogs] = useState([]);
  const [screenshot, setScreenshot] = useState(null);
  const logsEndRef = useRef(null);
  const ws = useRef(null);

  useEffect(() => {
    ws.current = new WebSocket('ws://localhost:8000/ws');
    
    ws.current.onopen = () => {
      console.log('Connected to WebSocket');
      addLog('System', 'Connected to server');
    };

    ws.current.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === 'log') {
        addLog('Agent', data.content);
      } else if (data.type === 'status') {
        addLog('System', data.content);
      } else if (data.type === 'screenshot') {
        setScreenshot(data.content);
      }
    };

    ws.current.onclose = () => {
      addLog('System', 'Disconnected from server');
    };

    return () => {
      if (ws.current) ws.current.close();
    };
  }, []);

  const addLog = (source, message) => {
    setLogs(prev => [...prev, { time: new Date().toLocaleTimeString(), source, message }]);
  };

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs]);

  const handleStart = async () => {
    if (!task) return;
    setIsRunning(true);
    setLogs([]); // Clear previous logs
    try {
      await fetch('http://localhost:8000/start-task', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task }),
      });
    } catch (e) {
      addLog('Error', 'Failed to start task');
      setIsRunning(false);
    }
  };

  const handleStop = async () => {
    try {
      await fetch('http://localhost:8000/stop-task', { method: 'POST' });
      setIsRunning(false);
      addLog('System', 'Stop requested');
    } catch (e) {
      addLog('Error', 'Failed to stop task');
    }
  };

  return (
    <div className="app-container">
      <header className="glass header">
        <h1>AI Browser Agent Pro</h1>
        <div className="status-indicator">
          <span className={`dot ${isRunning ? 'active' : ''}`}></span>
          {isRunning ? 'Running' : 'Ready'}
        </div>
      </header>

      <main className="main-content">
        <div className="left-panel glass">
          <div className="input-group">
            <label>Task Description</label>
            <textarea 
              className="input task-input" 
              placeholder="e.g. Go to github.com, search for 'playwright', and create a summary."
              value={task}
              onChange={(e) => setTask(e.target.value)}
              disabled={isRunning}
            />
          </div>
          <div className="controls">
            {!isRunning ? (
              <button className="btn start-btn" onClick={handleStart} disabled={!task}>
                Start Agent
              </button>
            ) : (
              <button className="btn stop-btn" onClick={handleStop} style={{background: '#ef4444'}}>
                Stop Agent
              </button>
            )}
          </div>
          
          <div className="logs-container">
            <h3>Execution Log</h3>
            <div className="logs-list">
              {logs.map((log, i) => (
                <div key={i} className="log-item">
                  <span className="log-time">{log.time}</span>
                  <span className={`log-source ${log.source.toLowerCase()}`}>{log.source}:</span>
                  <span className="log-message">{log.message}</span>
                </div>
              ))}
              <div ref={logsEndRef} />
            </div>
          </div>
        </div>

        <div className="right-panel glass">
          <h3>Live View</h3>
          <div className="viewport">
            {screenshot ? (
              <img src={screenshot} alt="Live Browser View" />
            ) : (
              <div className="placeholder">
                Waiting for browser stream...
              </div>
            )}
          </div>
        </div>
      </main>
      
      <style>{`
        .header {
          padding: 1rem 2rem;
          display: flex;
          justify-content: space-between;
          align-items: center;
          margin-bottom: 2rem;
          border-radius: 0 0 16px 16px;
        }
        .app-container {
          padding: 0 2rem 2rem 2rem;
          height: 100vh;
          box-sizing: border-box;
          max-width: 1600px;
          margin: 0 auto;
        }
        .main-content {
          display: grid;
          grid-template-columns: 400px 1fr;
          gap: 2rem;
          height: calc(100vh - 120px);
        }
        .left-panel, .right-panel {
          padding: 1.5rem;
          border-radius: 16px;
          display: flex;
          flex-direction: column;
        }
        .input-group {
          margin-bottom: 1.5rem;
        }
        .task-input {
          height: 120px;
          resize: none;
          margin-top: 0.5rem;
          font-size: 1rem;
        }
        .controls {
          margin-bottom: 1.5rem;
        }
        .btn { width: 100%; }
        
        .logs-container {
          flex: 1;
          display: flex;
          flex-direction: column;
          overflow: hidden;
        }
        .logs-list {
          flex: 1;
          overflow-y: auto;
          background: rgba(0,0,0,0.2);
          border-radius: 8px;
          padding: 1rem;
          font-family: 'Fira Code', monospace;
          font-size: 0.9rem;
        }
        .log-item {
          margin-bottom: 0.5rem;
          display: flex;
          gap: 0.5rem;
        }
        .log-time { color: var(--text-secondary); font-size: 0.8em; }
        .log-source.system { color: var(--accent-primary); }
        .log-source.agent { color: var(--accent-secondary); }
        .log-source.error { color: #ef4444; }
        
        .viewport {
          flex: 1;
          background: #000;
          border-radius: 8px;
          display: flex;
          align-items: center;
          justify-content: center;
          overflow: hidden;
          border: 1px solid var(--border-color);
        }
        .viewport img {
          max-width: 100%;
          max-height: 100%;
          object-fit: contain;
        }
        .placeholder {
          color: var(--text-secondary);
        }
        
        .dot {
          height: 10px;
          width: 10px;
          background-color: #ef4444;
          border-radius: 50%;
          display: inline-block;
          margin-right: 8px;
        }
        .dot.active {
          background-color: #22c55e;
          box-shadow: 0 0 10px #22c55e;
        }
        .status-indicator {
          display: flex;
          align-items: center;
          font-weight: 500;
        }
      `}</style>
    </div>
  );
}

export default App;
