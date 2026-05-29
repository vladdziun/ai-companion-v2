import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import UserEntry from './pages/UserEntry';
import CompanionSelection from './pages/CompanionSelection';
import AdminPanel from './pages/AdminPanel';
import Chat from './components/Chat';
import './App.css';

function App() {
  return (
    <Router>
      <div className="App">
        <Routes>
          <Route path="/" element={<UserEntry />} />
          <Route path="/companions" element={<CompanionSelection />} />
          <Route path="/admin" element={<AdminPanel />} />
          <Route path="/chat/:companionName" element={<Chat />} />
        </Routes>
      </div>
    </Router>
  );
}

export default App;