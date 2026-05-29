import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import './UserEntry.css';

const UserEntry = () => {
  const [userName, setUserName] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!userName.trim()) {
      setError('Please enter your name');
      return;
    }

    setIsLoading(true);
    setError('');

    try {
      // Create or get user
      const response = await fetch('/api/users', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ name: userName.trim() }),
      });

      if (response.ok) {
        const data = await response.json();
        // Store both user_id (for API calls) and display name
        localStorage.setItem('userId', data.user_id);
        localStorage.setItem('userName', data.name);
        navigate('/companions');
      } else {
        const errorData = await response.json();
        setError(errorData.detail || 'Failed to create user');
      }
    } catch (error) {
      console.error('Error creating user:', error);
      setError('Network error. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="user-entry-container">
      <div className="user-entry-card">
        <div className="welcome-header">
          <p className="subtitle">Welcome to</p>
          <h1>AI Companion</h1>
        </div>
        
        <form onSubmit={handleSubmit} className="user-entry-form">
          <div className="input-group">
            <input
              type="text"
              id="userName"
              value={userName}
              onChange={(e) => setUserName(e.target.value)}
              placeholder="Enter your name"
              disabled={isLoading}
              maxLength={50}
              autoFocus
            />
          </div>
          
          {error && <div className="error-message">{error}</div>}
          
          <button 
            type="submit" 
            className="continue-button"
            disabled={isLoading || !userName.trim()}
          >
            {isLoading ? 'Getting Started...' : 'Continue'}
          </button>
        </form>
        
        <div className="features-list">
          <div className="feature">
            <span className="feature-dot"></span>
            <span>Multiple unique companions</span>
          </div>
          <div className="feature">
            <span className="feature-dot"></span>
            <span>Distinct personalities</span>
          </div>
          <div className="feature">
            <span className="feature-dot"></span>
            <span>Personalized conversations</span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default UserEntry;