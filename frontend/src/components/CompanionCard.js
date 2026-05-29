import React from 'react';
import './CompanionCard.css';

// Deterministic accent color based on the companion name (no traits anymore).
const ACCENTS = ['#ff6b95', '#4ecdc4', '#95e1d3', '#a8e6cf', '#ffd93d', '#ff8a80', '#81c784', '#ce93d8', '#667eea'];
const accentFor = (name = '') => {
  let h = 0;
  for (let i = 0; i < name.length; i += 1) {
    h = (h * 31 + name.charCodeAt(i)) >>> 0;
  }
  return ACCENTS[h % ACCENTS.length];
};

const truncate = (str, n) => {
  if (!str) return '';
  const trimmed = str.trim();
  return trimmed.length > n ? `${trimmed.slice(0, n - 1)}…` : trimmed;
};

const CompanionCard = ({ companion, onSelect }) => {
  const accent = accentFor(companion.name);
  const tagline = truncate(companion.personality, 110);

  return (
    <div
      className="companion-card"
      style={{ '--accent-color': accent }}
      onClick={() => onSelect(companion)}
    >
      <div className="companion-avatar-wrapper">
        {companion.avatar_url ? (
          <img
            className="companion-avatar-img"
            src={`data:image/png;base64,${companion.avatar_url}`}
            alt={companion.name}
          />
        ) : (
          <div className="companion-avatar-fallback">
            {companion.name.charAt(0).toUpperCase()}
          </div>
        )}
        <div className="card-overlay">
          <div className="card-overlay-content">
            <div className="companion-name">
              {companion.name}
              {companion.age != null && <span className="companion-age">, {companion.age}</span>}
            </div>
            {tagline && (
              <div className="companion-description">{tagline}</div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default CompanionCard;
