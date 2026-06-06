import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import './Chat.css';

const API_BASE = 'http://localhost:8000';

const Chat = () => {
  const { companionName } = useParams();
  const navigate = useNavigate();
  const [companion, setCompanion] = useState(null);
  const [userName, setUserName] = useState('');
  const [userId, setUserId] = useState('');
  const [messages, setMessages] = useState([]);
  const [inputValue, setInputValue] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [connectionStatus, setConnectionStatus] = useState('checking');
  const [error, setError] = useState(null);
  const [metrics, setMetrics] = useState({ intimacy_level: 0 });
  const [hasMoreHistory, setHasMoreHistory] = useState(false);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const messagesEndRef = useRef(null);
  const messagesContainerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const conversationStartedRef = useRef(false);
  const historyLoadedRef = useRef(false);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const loadMessageHistory = useCallback(async (storedUserId, beforeTimestamp = null) => {
    try {
      let url = `/api/users/${storedUserId}/companions/${companionName}/messages?limit=50`;
      if (beforeTimestamp) {
        url += `&before=${encodeURIComponent(beforeTimestamp)}`;
      }
      const response = await fetch(url);
      if (!response.ok) return { messages: [], has_more: false };
      return await response.json();
    } catch (err) {
      console.error('Error loading message history:', err);
      return { messages: [], has_more: false };
    }
  }, [companionName]);

  const loadOlderMessages = useCallback(async () => {
    if (isLoadingHistory || !hasMoreHistory || messages.length === 0) return;
    setIsLoadingHistory(true);

    const storedUserId = localStorage.getItem('userId');
    if (!storedUserId) { setIsLoadingHistory(false); return; }

    const oldestTimestamp = messages[0]?.created_at;
    if (!oldestTimestamp) { setIsLoadingHistory(false); return; }

    const container = messagesContainerRef.current;
    const prevScrollHeight = container ? container.scrollHeight : 0;

    const data = await loadMessageHistory(storedUserId, oldestTimestamp);
    setHasMoreHistory(data.has_more);

    if (data.messages.length > 0) {
      const olderMsgs = data.messages.map(msg => ({
        id: msg.id,
        text: msg.content,
        sender: msg.role === 'user' ? 'user' : 'assistant',
        timestamp: new Date(msg.created_at),
        created_at: msg.created_at,
        image: msg.image_base64 || null,
        imageSeed: msg.image_seed || null,
        photoMeta: msg.photo_meta || null,
      }));
      setMessages(prev => [...olderMsgs, ...prev]);

      // Preserve scroll position after prepending
      requestAnimationFrame(() => {
        if (container) {
          container.scrollTop = container.scrollHeight - prevScrollHeight;
        }
      });
    }
    setIsLoadingHistory(false);
  }, [isLoadingHistory, hasMoreHistory, messages, loadMessageHistory]);

  const startConversation = useCallback(async () => {
    try {
      const storedUserId = localStorage.getItem('userId');
      if (!storedUserId) return;

      // Prevent multiple calls
      if (conversationStartedRef.current) return;
      conversationStartedRef.current = true;

      // Load message history from DB first
      if (!historyLoadedRef.current) {
        historyLoadedRef.current = true;
        const historyData = await loadMessageHistory(storedUserId);
        setHasMoreHistory(historyData.has_more);

        if (historyData.messages.length > 0) {
          const loadedMessages = historyData.messages.map(msg => ({
            id: msg.id,
            text: msg.content,
            sender: msg.role === 'user' ? 'user' : 'assistant',
            timestamp: new Date(msg.created_at),
            created_at: msg.created_at,
            image: msg.image_base64 || null,
            imageSeed: msg.image_seed || null,
            photoMeta: msg.photo_meta || null,
          }));
          setMessages(loadedMessages);
          // History exists — skip greeting, do not re-trigger start-conversation
          return;
        }
      }

      // No history — first visit, get greeting
      if (messages.length > 0) return;

      const response = await fetch(`/api/users/${storedUserId}/companions/${companionName}/start-conversation`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
      });

      if (response.ok) {
        const data = await response.json();
        // Backend now returns `opening_messages: list[str]` (multi-message
        // scene-setting cold open). Fall back to `opening_message` for
        // backwards compat.
        const openings = Array.isArray(data.opening_messages) && data.opening_messages.length > 0
          ? data.opening_messages
          : (data.opening_message ? [data.opening_message] : []);

        if (openings.length > 0) {
          // Drop each opener as its own bubble, staggered so they feel like
          // real messages arriving rather than landing all at once.
          for (let i = 0; i < openings.length; i++) {
            const text = openings[i];
            const id = Date.now() + i;
            // First message lands immediately, subsequent ones wait a random
            // 1.0–1.5s so the cadence feels human, not metronomic.
            if (i > 0) {
              const delay = 1000 + Math.floor(Math.random() * 500);
              await new Promise(r => setTimeout(r, delay));
            }
            setMessages(prev => {
              // Don't append if the user already started messaging.
              if (prev.some(m => m.sender === 'user')) return prev;
              return [
                ...prev,
                {
                  id,
                  text,
                  sender: 'assistant',
                  timestamp: new Date(),
                },
              ];
            });
          }
        }
      }
    } catch (error) {
      console.error('Error starting conversation:', error);
      // Don't show error to user for opening message, just continue with empty chat
    }
  }, [companionName, messages.length, loadMessageHistory]);

  const loadCompanionInfo = useCallback(async () => {
    try {
      const response = await fetch(`/api/companions/${companionName}`);
      if (response.ok) {
        const companionData = await response.json();
        setCompanion(companionData);
        // Start conversation after loading companion info
        startConversation();
      } else {
        setError('Companion not found');
      }
    } catch (error) {
      console.error('Error loading companion:', error);
      setError('Failed to load companion information');
    }
  }, [companionName, startConversation]);

  const checkConnection = async () => {
    try {
      const response = await fetch(`${API_BASE}/health`);
      const data = await response.json();
      setConnectionStatus(data.ollama_available ? 'online' : 'offline');
      if (!data.ollama_available) {
        setError('AI model is not available. Please check the connection.');
      } else {
        setError(null);
      }
    } catch (err) {
      setConnectionStatus('offline');
      setError('Cannot connect to the backend server.');
    }
  };

  const fetchMetrics = useCallback(async () => {
    try {
      const storedUserId = localStorage.getItem('userId');
      if (!storedUserId || !companionName) return;

      const response = await fetch(`/api/users/${storedUserId}/companions/${companionName}/relationship`);
      if (response.ok) {
        const data = await response.json();
        setMetrics({
          intimacy_level: data.intimacy_level || 0
        });
      }
    } catch (error) {
      console.error('Error fetching metrics:', error);
    }
  }, [companionName]);

  useEffect(() => {
    // Check if user is logged in
    const storedUserId = localStorage.getItem('userId');
    const storedUserName = localStorage.getItem('userName');
    if (!storedUserId) {
      navigate('/');
      return;
    }
    setUserId(storedUserId);
    setUserName(storedUserName || '');

    // Load companion info and check connection
    loadCompanionInfo();
    checkConnection();

    // Fetch metrics initially
    fetchMetrics();
  }, [companionName, navigate, loadCompanionInfo, fetchMetrics]);

  const formatTime = (timestamp) => {
    return new Date(timestamp).toLocaleTimeString([], { 
      hour: '2-digit', 
      minute: '2-digit' 
    });
  };

  const shouldShowTimestamp = (message, messages, index) => {
    // Show timestamp for last message or if next message is from different sender or has significant time gap
    if (index === messages.length - 1) return true;
    if (messages[index + 1].sender !== message.sender) return true;
    
    const timeDiff = new Date(messages[index + 1].timestamp) - new Date(message.timestamp);
    return timeDiff > 300000; // 5 minutes
  };

  const isGroupedMessage = (message, messages, index) => {
    if (index === 0) return false;
    const prevMessage = messages[index - 1];
    if (prevMessage.sender !== message.sender) return false;
    
    // Group if messages are within 5 minutes of each other
    const timeDiff = new Date(message.timestamp) - new Date(prevMessage.timestamp);
    return timeDiff <= 300000;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    
    if (!inputValue.trim() || isLoading) return;
    
    const userMessage = inputValue.trim();
    setInputValue('');
    setError(null);
    
    // Add user message
    const newUserMessage = {
      id: Date.now(),
      text: userMessage,
      sender: 'user',
      timestamp: new Date()
    };
    
    setMessages(prev => [...prev, newUserMessage]);
    setIsLoading(true);
    setIsTyping(true);

    try {
      // Create abort controller for this request
      abortControllerRef.current = new AbortController();
      
      const response = await fetch(`/api/chat/${userId}/${companionName}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ message: userMessage }),
        signal: abortControllerRef.current.signal
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // Check if response is JSON (image response) or streaming (text response)
      const contentType = response.headers.get('content-type');
      
      if (contentType && contentType.includes('application/json')) {
        // Image response - get JSON directly
        const data = await response.json();
        
        setIsTyping(false);
        
        if (data.has_image && data.image_base64) {
          // Create assistant message with image
          const assistantMessage = {
            id: Date.now() + 1,
            text: data.message,
            sender: 'assistant',
            timestamp: new Date(),
            image: data.image_base64,
            imageSeed: data.image_seed
          };
          setMessages(prev => [...prev, assistantMessage]);
        } else {
          // No image, just text
          const assistantMessage = {
            id: Date.now() + 1,
            text: data.message || 'Sorry, something went wrong.',
            sender: 'assistant',
            timestamp: new Date()
          };
          setMessages(prev => [...prev, assistantMessage]);
          
          if (data.error) {
            console.error('Image generation error:', data.error);
          }
        }
        
        // Fetch updated metrics after conversation
        fetchMetrics();
      } else {
        // Streaming text response (normal conversation)
        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        // Track the bubble we're currently writing into. We may swap it out
        // mid-stream if the backend emits a `split` event (multi-message reply).
        let currentBubbleId = Date.now() + 1;
        const initialBubble = {
          id: currentBubbleId,
          text: '',
          sender: 'assistant',
          timestamp: new Date(),
        };
        setMessages(prev => [...prev, initialBubble]);
        setIsTyping(false);

        let buffer = '';

        while (true) {
          const { done, value } = await reader.read();

          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() || ''; // Keep incomplete line in buffer

          for (const line of lines) {
            if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6));

                if (data.error) {
                  setError(data.error);
                  break;
                }

                if (data.split) {
                  // Backend signaled a multi-message split. Wait a random
                  // 1.0–1.5s so the previous bubble feels like a sent
                  // message before the next one starts arriving — mimics
                  // real texting cadence.
                  const delay = 1000 + Math.floor(Math.random() * 500);
                  await new Promise(r => setTimeout(r, delay));
                  const newId = Date.now() + Math.floor(Math.random() * 1000);
                  currentBubbleId = newId;
                  setMessages(prev => [
                    ...prev,
                    {
                      id: newId,
                      text: '',
                      sender: 'assistant',
                      timestamp: new Date(),
                    },
                  ]);
                  continue;
                }

                if (data.text) {
                  const bubbleId = currentBubbleId;
                  setMessages(prev =>
                    prev.map(msg =>
                      msg.id === bubbleId
                        ? { ...msg, text: msg.text + data.text }
                        : msg
                    )
                  );
                }

                if (data.done) {
                  // Attach photo metadata to current bubble if present
                  if (data.photo_meta) {
                    const photoId = currentBubbleId;
                    setMessages(prev =>
                      prev.map(msg =>
                        msg.id === photoId
                          ? { ...msg, photoMeta: data.photo_meta }
                          : msg
                      )
                    );
                  }
                  // Fetch updated metrics after conversation
                  fetchMetrics();
                  break;
                }
              } catch (parseError) {
                console.error('Error parsing SSE data:', parseError);
              }
            }
          }
        }

        // Clean up any empty bubbles that resulted from a trailing split.
        setMessages(prev =>
          prev.filter(m => m.sender !== 'assistant' || (m.text && m.text.trim()) || m.image)
        );
      }
      
    } catch (err) {
      if (err.name === 'AbortError') {
        console.log('Request aborted');
      } else {
        setError('Failed to get response from AI. Please try again.');
        console.error('Error:', err);
      }
    } finally {
      setIsLoading(false);
      setIsTyping(false);
      abortControllerRef.current = null;
    }
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
    // Allow Shift+Enter for new lines
  };

  return (
    <div className="chat-page">
      <header className="chat-header">
        <div className="companion-info">
          <div className="header-left">
            <button 
              className="back-button"
              onClick={() => navigate('/companions')}
            >
              ← Back
            </button>
          </div>
          
          <div className="header-center">
            <div className="companion-details">
              <div className="companion-text">
                <h1>{companion?.name || 'Loading...'}</h1>
                <p className="status-text">
                  {connectionStatus === 'online' && `${companion?.name || 'Companion'} is online and ready to chat`}
                  {connectionStatus === 'offline' && `${companion?.name || 'Companion'} is currently offline`}
                  {connectionStatus === 'checking' && `Connecting to ${companion?.name || 'companion'}...`}
                </p>
              </div>
            </div>
          </div>

          <div className="header-right">
            <div className="intimacy-indicator">
              <span className="intimacy-label">Intimacy</span>
              <div className="intimacy-dots">
                {[1, 2, 3, 4, 5].map(level => (
                  <div
                    key={level}
                    className={`intimacy-dot ${level <= metrics.intimacy_level ? 'active' : ''}`}
                  />
                ))}
              </div>
            </div>
          </div>
        </div>
      </header>

      {error && (
        <div className="error-banner">
          ⚠️ {error}
          <button onClick={checkConnection} className="retry-button">
            Retry
          </button>
        </div>
      )}

      <div className="chat-container">
        <div className="messages" ref={messagesContainerRef} onScroll={(e) => {
          if (e.target.scrollTop < 80 && hasMoreHistory && !isLoadingHistory) {
            loadOlderMessages();
          }
        }}>
          <div className="messages-content">
            {isLoadingHistory && (
              <div className="loading-history">
                <div className="loading-history-spinner"></div>
                <span>Loading older messages...</span>
              </div>
            )}

            
            {messages.map((message, index) => (
              <div key={message.id} className={`message-container ${message.sender} ${isGroupedMessage(message, messages, index) ? 'grouped' : ''}`}>
                <div className={`message ${message.sender}`}>
                  <div className="message-content">
                    {message.image && (
                      <div className="message-image">
                        <img 
                          src={`data:image/png;base64,${message.image}`}
                          alt="Companion"
                          className="chat-image"
                        />
                      </div>
                    )}
                    <div className="message-bubble">
                      {message.text}
                      {message.photoMeta && (
                        <div className="photo-placeholder">
                          <div className="photo-placeholder-icon">📷</div>
                          <span className="photo-placeholder-label">
                            Photo • {message.photoMeta.mood}
                          </span>
                        </div>
                      )}
                    </div>
                    {shouldShowTimestamp(message, messages, index) && (
                      <div className="message-timestamp">
                        {formatTime(message.timestamp)}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ))}
            
            {isTyping && (
              <div className="message-container assistant">
                <div className="typing-indicator">
                  <div className="typing-dots">
                    <div className="typing-dot"></div>
                    <div className="typing-dot"></div>
                    <div className="typing-dot"></div>
                  </div>
                </div>
              </div>
            )}
            
            <div ref={messagesEndRef} />
          </div>
          
          <form onSubmit={handleSubmit} className="input-form">
            <textarea
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyPress={handleKeyPress}
              placeholder="Write a message..."
              className="input-field"
              disabled={isLoading || connectionStatus === 'offline'}
              rows="1"
              style={{
                resize: 'none',
                overflow: 'hidden',
                height: 'auto',
                minHeight: '44px'
              }}
              onInput={(e) => {
                e.target.style.height = 'auto';
                const newHeight = Math.min(e.target.scrollHeight, 120);
                e.target.style.height = Math.max(newHeight, 44) + 'px';
              }}
            />
            <button
              type="submit"
              disabled={!inputValue.trim() || isLoading || connectionStatus === 'offline'}
              className="send-button"
            >
              {isLoading ? '...' : '➤'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};

export default Chat;