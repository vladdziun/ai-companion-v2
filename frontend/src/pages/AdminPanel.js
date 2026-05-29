import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import './AdminPanel.css';

const BLANK = {
  name: '',
  age: 22,
  personality: '',
  backstory: '',
  appearance: '',
  speaking_style: '',
  nsfw_style: '',
  image_prompt_base: '',
};

const RICH_FIELDS = [
  { key: 'personality', label: 'Personality', placeholder: 'A paragraph describing core traits, temperament, humor, quirks…', rows: 4 },
  { key: 'backstory', label: 'Backstory', placeholder: 'Where she\'s from, what she does, key life events…', rows: 4 },
  { key: 'appearance', label: 'Appearance', placeholder: 'Hair, eyes, skin, build, style of dress…', rows: 3 },
  { key: 'speaking_style', label: 'Speaking Style', placeholder: 'Pet names, sentence length, slang, emoji habits…', rows: 3 },
  { key: 'nsfw_style', label: 'NSFW / Intimate Style', placeholder: 'How she behaves once the user initiates intimacy…', rows: 3 },
  { key: 'image_prompt_base', label: 'Image Prompt Base (Stable Diffusion)', placeholder: 'photorealistic portrait of …, lighting, lens, style…', rows: 3 },
];

const AdminPanel = () => {
  const [createData, setCreateData] = useState(BLANK);
  const [existingCompanions, setExistingCompanions] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [editData, setEditData] = useState(null);
  const [deleteConfirmId, setDeleteConfirmId] = useState(null);
  const [llmProvider, setLlmProvider] = useState(null);
  const [llmProviders, setLlmProviders] = useState({});
  const [switchingProvider, setSwitchingProvider] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    fetchExistingCompanions();
    fetchLlmProvider();
  }, []);

  const fetchExistingCompanions = async () => {
    try {
      const response = await fetch('/api/companions');
      if (response.ok) setExistingCompanions(await response.json());
    } catch (err) {
      console.error('Error fetching companions:', err);
    }
  };

  const fetchLlmProvider = async () => {
    try {
      const response = await fetch('/api/llm-provider');
      if (response.ok) {
        const data = await response.json();
        setLlmProvider(data.active);
        setLlmProviders(data.providers || {});
      }
    } catch (err) {
      console.error('Error fetching LLM provider:', err);
    }
  };

  const switchLlmProvider = async (provider) => {
    setSwitchingProvider(true);
    try {
      const response = await fetch('/api/llm-provider', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider }),
      });
      if (response.ok) {
        const data = await response.json();
        setLlmProvider(data.active);
      }
    } catch (err) {
      console.error('Error switching LLM provider:', err);
    } finally {
      setSwitchingProvider(false);
    }
  };

  const handleCreateChange = (field, value) => {
    setCreateData((prev) => ({ ...prev, [field]: value }));
    setError('');
    setSuccess('');
  };

  const validate = (data) => {
    if (!data.name.trim()) return 'Name is required';
    if (!data.personality.trim()) return 'Personality is required';
    if (!data.image_prompt_base.trim()) return 'Image prompt base is required';
    if (!Number.isFinite(Number(data.age)) || Number(data.age) < 18) return 'Age must be 18 or older';
    return null;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const err = validate(createData);
    if (err) { setError(err); return; }

    setIsLoading(true);
    setError('');
    try {
      const response = await fetch('/api/companions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...createData, age: Number(createData.age) }),
      });
      if (response.ok) {
        const created = await response.json();
        setSuccess(`Created companion: ${created.name}. Avatar generating in background.`);
        setCreateData(BLANK);
        fetchExistingCompanions();
      } else {
        const data = await response.json();
        setError(data.detail || 'Failed to create companion');
      }
    } catch (err) {
      setError('Network error. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const startEditing = (companion) => {
    setEditingId(companion.id);
    setEditData({
      name: companion.name || '',
      age: companion.age ?? 22,
      personality: companion.personality || '',
      backstory: companion.backstory || '',
      appearance: companion.appearance || '',
      speaking_style: companion.speaking_style || '',
      nsfw_style: companion.nsfw_style || '',
      image_prompt_base: companion.image_prompt_base || '',
    });
    setError('');
    setSuccess('');
  };

  const cancelEditing = () => {
    setEditingId(null);
    setEditData(null);
  };

  const handleEditChange = (field, value) => {
    setEditData((prev) => ({ ...prev, [field]: value }));
  };

  const saveEdit = async (originalName) => {
    const err = validate(editData);
    if (err) { setError(err); return; }

    setIsLoading(true);
    setError('');
    try {
      const response = await fetch(`/api/companions/${encodeURIComponent(originalName)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...editData, age: Number(editData.age) }),
      });
      if (response.ok) {
        setSuccess(`Updated companion: ${editData.name}`);
        setEditingId(null);
        setEditData(null);
        fetchExistingCompanions();
      } else {
        const data = await response.json();
        setError(data.detail || 'Failed to update companion');
      }
    } catch (err) {
      setError('Network error. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const deleteCompanion = async (name) => {
    setIsLoading(true);
    setError('');
    try {
      const response = await fetch(`/api/companions/${encodeURIComponent(name)}`, { method: 'DELETE' });
      if (response.ok || response.status === 204) {
        setSuccess(`Deleted companion: ${name}`);
        setDeleteConfirmId(null);
        fetchExistingCompanions();
      } else {
        const data = await response.json();
        setError(data.detail || 'Failed to delete companion');
      }
    } catch (err) {
      setError('Network error. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  const renderFields = (data, onChange) => (
    <>
      <div className="form-row">
        <div className="input-group">
          <label>Name *</label>
          <input
            type="text"
            value={data.name}
            onChange={(e) => onChange('name', e.target.value)}
            maxLength={50}
            disabled={isLoading}
          />
        </div>
        <div className="input-group">
          <label>Age *</label>
          <input
            type="number"
            min={18}
            max={120}
            value={data.age}
            onChange={(e) => onChange('age', e.target.value)}
            disabled={isLoading}
          />
        </div>
      </div>
      {RICH_FIELDS.map(({ key, label, placeholder, rows }) => (
        <div className="input-group" key={key}>
          <label>{label}{(key === 'personality' || key === 'image_prompt_base') && ' *'}</label>
          <textarea
            value={data[key]}
            onChange={(e) => onChange(key, e.target.value)}
            placeholder={placeholder}
            rows={rows}
            disabled={isLoading}
          />
        </div>
      ))}
    </>
  );

  return (
    <div className="admin-panel-container">
      <div className="admin-header">
        <h1>Admin Panel</h1>
        <p>Create and manage AI companions</p>

        {llmProvider && (
          <div className="llm-provider-toggle">
            <span className="toggle-label">LLM Provider:</span>
            <div className="toggle-buttons">
              {Object.entries(llmProviders).map(([key, info]) => (
                <button
                  key={key}
                  className={`toggle-btn ${llmProvider === key ? 'active' : ''}`}
                  onClick={() => switchLlmProvider(key)}
                  disabled={switchingProvider || llmProvider === key}
                >
                  <span className={`status-dot ${llmProvider === key ? 'on' : 'off'}`} />
                  {info.label}
                </button>
              ))}
            </div>
            <span className="toggle-model">Model: {llmProviders[llmProvider]?.model}</span>
          </div>
        )}

        <button
          className="back-button"
          onClick={() => navigate('/companions')}
        >
          ← Back to Companions
        </button>
      </div>

      <div className="admin-content">
        <div className="create-companion-section">
          <h2>Create New Companion</h2>
          {error && <div className="error-message">{error}</div>}
          {success && <div className="success-message">{success}</div>}

          <form onSubmit={handleSubmit} className="companion-form">
            {renderFields(createData, handleCreateChange)}
            <div className="form-actions">
              <button
                type="submit"
                className="create-button"
                disabled={isLoading || !createData.name.trim()}
              >
                {isLoading ? 'Creating…' : 'Create Companion'}
              </button>
            </div>
          </form>
        </div>

        <div className="existing-companions-section">
          <h2>Existing Companions ({existingCompanions.length})</h2>

          {existingCompanions.length === 0 ? (
            <div className="no-companions"><p>No companions created yet.</p></div>
          ) : (
            <div className="companions-list">
              {existingCompanions.map((companion) => (
                <div key={companion.id} className={`companion-item ${editingId === companion.id ? 'editing' : ''}`}>
                  {editingId === companion.id ? (
                    <div className="inline-edit-form">
                      {renderFields(editData, handleEditChange)}
                      <div className="edit-actions">
                        <button className="save-button" onClick={() => saveEdit(companion.name)} disabled={isLoading}>
                          {isLoading ? 'Saving…' : 'Save'}
                        </button>
                        <button className="cancel-button" onClick={cancelEditing} disabled={isLoading}>Cancel</button>
                      </div>
                    </div>
                  ) : (
                    <div className="companion-basic-info">
                      {companion.avatar_url ? (
                        <img
                          className="companion-avatar-img"
                          src={`data:image/png;base64,${companion.avatar_url}`}
                          alt={companion.name}
                        />
                      ) : (
                        <span className="companion-avatar">
                          {companion.name.charAt(0).toUpperCase()}
                        </span>
                      )}
                      <div className="companion-details">
                        <div className="companion-name">{companion.name}{companion.age != null ? `, ${companion.age}` : ''}</div>
                        <div className="companion-meta">
                          {(companion.personality || '').slice(0, 140)}{(companion.personality || '').length > 140 ? '…' : ''}
                        </div>
                      </div>
                      <div className="companion-actions">
                        <button className="edit-btn" onClick={() => startEditing(companion)} title="Edit">✏️</button>
                        {deleteConfirmId === companion.id ? (
                          <span className="delete-confirm">
                            <button className="confirm-delete-btn" onClick={() => deleteCompanion(companion.name)}>Yes, delete</button>
                            <button className="cancel-delete-btn" onClick={() => setDeleteConfirmId(null)}>No</button>
                          </span>
                        ) : (
                          <button className="delete-btn" onClick={() => setDeleteConfirmId(companion.id)} title="Delete">🗑️</button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default AdminPanel;
