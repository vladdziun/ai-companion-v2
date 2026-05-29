import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import CompanionCard from '../components/CompanionCard';
import './CompanionSelection.css';

const CompanionSelection = () => {
  const [companions, setCompanions] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [userName, setUserName] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    // Get user name from localStorage
    const storedUserName = localStorage.getItem('userName');
    if (!storedUserName) {
      navigate('/');
      return;
    }
    setUserName(storedUserName);
    
    // Fetch companions
    fetchCompanions();
  }, [navigate]);

  const fetchCompanions = async () => {
    try {
      const response = await fetch('/api/companions');
      if (response.ok) {
        const companionsData = await response.json();
        setCompanions(companionsData);
      } else {
        setError('Failed to load companions');
      }
    } catch (error) {
      console.error('Error fetching companions:', error);
      setError('Network error. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleCompanionSelect = (companion) => {
    // Navigate to chat immediately - conversation will start in Chat component
    navigate(`/chat/${companion.name}`);
  };

  if (isLoading) {
    return (
      <div className="companion-selection-container">
        <div className="loading-spinner">
          <div className="spinner"></div>
          <p>Loading your companions...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="companion-selection-container">
      <div className="selection-header">
        <p className="greeting">Hello, <strong>{userName}</strong></p>
        <h1>Choose your companion</h1>
        
        <div className="user-actions">
          <button 
            className="action-btn"
            onClick={() => {
              localStorage.removeItem('userId');
              localStorage.removeItem('userName');
              navigate('/');
            }}
          >
            Change User
          </button>
          <button 
            className="action-btn"
            onClick={() => navigate('/admin')}
          >
            Admin Panel
          </button>
        </div>
      </div>

      {error && (
        <div className="error-message">
          {error}
          <button onClick={fetchCompanions} className="retry-btn">Retry</button>
        </div>
      )}

      <div className="companions-grid">
        {companions.length === 0 ? (
          <div className="no-companions">
            <p>No companions available yet.</p>
            <button onClick={() => navigate('/admin')} className="create-companion-btn">
              Create First Companion
            </button>
          </div>
        ) : (
          companions.map((companion) => (
            <CompanionCard
              key={companion.id}
              companion={companion}
              onSelect={handleCompanionSelect}
            />
          ))
        )}
      </div>
    </div>
  );
};

export default CompanionSelection;