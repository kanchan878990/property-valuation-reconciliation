document.addEventListener('DOMContentLoaded', () => {
  // DOM Elements
  const formIngest = document.getElementById('form-ingest-event');
  const responseBanner = document.getElementById('ingest-response-banner');
  const selectProperty = document.getElementById('select-property');
  const stateDisplayContainer = document.getElementById('state-display-container');
  const auditTbody = document.getElementById('audit-tbody');
  const modelsContainer = document.getElementById('models-container');
  const btnResetDb = document.getElementById('btn-reset-db');
  const btnRefreshAudit = document.getElementById('btn-refresh-audit');
  const btnExportAudit = document.getElementById('btn-export-audit');

  // Drift Elements
  const driftStatusBadge = document.getElementById('drift-status-badge');
  const driftPctVal = document.getElementById('drift-pct-val');
  const driftDesc = document.getElementById('drift-desc');
  const btnSimDrift = document.getElementById('btn-sim-drift');
  const btnRetrainModels = document.getElementById('btn-retrain-models');

  // Time Travel Elements
  const timeTravelSection = document.getElementById('time-travel-section');
  const timeTravelSlider = document.getElementById('time-travel-slider');
  const timeTravelStepLabel = document.getElementById('time-travel-step-label');
  const timeTravelMeta = document.getElementById('time-travel-meta');

  // Stats Elements
  const statPropertiesCount = document.getElementById('stat-properties-count');
  const statEventsCount = document.getElementById('stat-events-count');
  const statAuditsCount = document.getElementById('stat-audits-count');

  // Preset Buttons
  const presetMultiSource = document.getElementById('preset-multi-source');
  const presetDuplicate = document.getElementById('preset-duplicate');
  const presetOutOfOrder = document.getElementById('preset-out-of-order');
  const presetConflict = document.getElementById('preset-conflict');

  let currentSelectedPropertyId = null;
  let currentPropertyHistory = [];
  let allAuditsCache = [];

  // Formatting helpers
  const formatCurrency = (val) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      maximumFractionDigits: 0
    }).format(val || 0);
  };

  const formatDate = (isoStr) => {
    if (!isoStr) return 'N/A';
    try {
      const dt = new Date(isoStr);
      return dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) + ' ' + dt.toLocaleDateString();
    } catch {
      return isoStr;
    }
  };

  // Show Banner Message
  const showBanner = (type, message) => {
    responseBanner.className = `response-banner ${type}`;
    responseBanner.innerHTML = message;
    responseBanner.classList.remove('hidden');
    setTimeout(() => {
      responseBanner.classList.add('hidden');
    }, 6000);
  };

  // Fetch Models
  async function loadModels() {
    try {
      const res = await fetch('/models');
      const data = await res.json();
      modelsContainer.innerHTML = '';

      Object.values(data).forEach(m => {
        const card = document.createElement('div');
        card.className = 'model-card';
        card.innerHTML = `
          <div class="model-name">${m.model_name}</div>
          <div class="model-version">${m.version}</div>
          <div class="model-metrics-list">
            <div class="model-metric-row">
              <span class="model-metric-label">Calibrated Confidence:</span>
              <span class="model-metric-value">${(m.confidence_score * 100).toFixed(1)}%</span>
            </div>
            <div class="model-metric-row">
              <span class="model-metric-label">Validation MAE:</span>
              <span class="model-metric-value">${formatCurrency(m.mae)}</span>
            </div>
            <div class="model-metric-row">
              <span class="model-metric-label">R² Score:</span>
              <span class="model-metric-value">${m.r2_score}</span>
            </div>
          </div>
        `;
        modelsContainer.appendChild(card);
      });
    } catch (err) {
      console.error('Failed to load models:', err);
    }
  }

  // Fetch Drift Metrics
  async function loadDriftMetrics() {
    try {
      const res = await fetch('/drift');
      const data = await res.json();

      driftPctVal.textContent = `${data.drift_percentage > 0 ? '+' : ''}${data.drift_percentage}% Drift`;
      driftDesc.textContent = data.message;

      if (data.status === 'CRITICAL_DRIFT') {
        driftStatusBadge.className = 'badge badge-danger';
        driftStatusBadge.textContent = '🚨 Critical Drift';
        driftPctVal.style.color = 'var(--color-danger)';
      } else if (data.status === 'WARNING_DRIFT') {
        driftStatusBadge.className = 'badge badge-warning';
        driftStatusBadge.textContent = '⚠️ Elevated Variance';
        driftPctVal.style.color = 'var(--color-warning)';
      } else {
        driftStatusBadge.className = 'badge badge-accent';
        driftStatusBadge.textContent = 'Health: Optimal';
        driftPctVal.style.color = 'var(--color-accent)';
      }
    } catch (err) {
      console.error('Failed to load drift metrics:', err);
    }
  }

  // Fetch Properties & Reconciled State
  async function loadProperties() {
    try {
      const res = await fetch('/properties');
      const properties = await res.json();
      
      statPropertiesCount.textContent = properties.length;

      // Update dropdown
      const prevVal = selectProperty.value;
      selectProperty.innerHTML = '';

      if (properties.length === 0) {
        selectProperty.innerHTML = '<option value="">-- No Properties Yet --</option>';
        stateDisplayContainer.innerHTML = '<div class="empty-state">Submit an event or run a preset above to inspect reconciled property state.</div>';
        timeTravelSection.classList.add('hidden');
        return;
      }

      properties.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.property_id;
        opt.textContent = `${p.property_id} (${formatCurrency(p.valuation)})`;
        selectProperty.appendChild(opt);
      });

      if (prevVal && properties.some(p => p.property_id === prevVal)) {
        selectProperty.value = prevVal;
      } else {
        selectProperty.value = properties[0].property_id;
      }

      currentSelectedPropertyId = selectProperty.value;
      renderPropertyState(properties.find(p => p.property_id === currentSelectedPropertyId));
      await loadTimeTravelHistory(currentSelectedPropertyId);
    } catch (err) {
      console.error('Failed to load properties:', err);
    }
  }

  function renderPropertyState(state) {
    if (!state) {
      stateDisplayContainer.innerHTML = '<div class="empty-state">No state available for selected property.</div>';
      return;
    }

    const confPct = Math.round(state.confidence_score * 100);

    stateDisplayContainer.innerHTML = `
      <div class="valuation-hero">
        <div>
          <div class="valuation-label">Reconciled Consensus Valuation</div>
          <div class="valuation-amount">${formatCurrency(state.valuation)}</div>
        </div>
        <div class="valuation-badges">
          <span class="badge badge-source">Source: ${state.source}</span>
          <span class="badge badge-model">Model: ${state.model_used}</span>
          <span class="badge badge-accent">v${state.version || 1}</span>
        </div>
      </div>

      <div class="confidence-bar-container">
        <div class="confidence-header">
          <span>Model Confidence Weight</span>
          <span>${confPct}%</span>
        </div>
        <div class="progress-track">
          <div class="progress-fill" style="width: ${confPct}%"></div>
        </div>
      </div>

      <div class="state-meta-grid">
        <div class="state-meta-item">
          <div class="state-meta-label">Winning Timestamp</div>
          <div class="state-meta-val">${formatDate(state.event_timestamp)}</div>
        </div>
        <div class="state-meta-item">
          <div class="state-meta-label">Last Reconciled</div>
          <div class="state-meta-val">${formatDate(state.reconciled_at || state.decision_timestamp)}</div>
        </div>
        <div class="state-meta-item">
          <div class="state-meta-label">Property ID</div>
          <div class="state-meta-val">${state.property_id}</div>
        </div>
      </div>
    `;
  }

  // Time Travel History
  async function loadTimeTravelHistory(propertyId) {
    if (!propertyId) {
      timeTravelSection.classList.add('hidden');
      return;
    }
    try {
      const res = await fetch(`/properties/${propertyId}/history`);
      if (!res.ok) return;
      const data = await res.json();
      currentPropertyHistory = data.audit_trail || [];

      if (currentPropertyHistory.length <= 1) {
        timeTravelSection.classList.add('hidden');
        return;
      }

      timeTravelSection.classList.remove('hidden');
      timeTravelSlider.min = 1;
      timeTravelSlider.max = currentPropertyHistory.length;
      timeTravelSlider.value = currentPropertyHistory.length;
      timeTravelStepLabel.textContent = `Step ${currentPropertyHistory.length} of ${currentPropertyHistory.length} (Latest)`;
      const latestAudit = currentPropertyHistory[currentPropertyHistory.length - 1];
      timeTravelMeta.textContent = `Decision: "${latestAudit.reason}" (${formatDate(latestAudit.decision_timestamp)})`;
    } catch (err) {
      console.error('Failed to load history for time travel:', err);
    }
  }

  timeTravelSlider.addEventListener('input', (e) => {
    const idx = parseInt(e.target.value) - 1;
    if (currentPropertyHistory[idx]) {
      const step = currentPropertyHistory[idx];
      timeTravelStepLabel.textContent = `Step ${idx + 1} of ${currentPropertyHistory.length}`;
      timeTravelMeta.textContent = `Decision: "${step.reason}" (${formatDate(step.decision_timestamp)})`;
      renderPropertyState({
        property_id: step.property_id,
        valuation: step.valuation,
        source: step.source,
        model_used: step.model_used,
        confidence_score: step.confidence_score,
        event_timestamp: step.decision_timestamp,
        reconciled_at: step.decision_timestamp,
        version: idx + 1
      });
    }
  });

  // Fetch Audit Trail
  async function loadAuditTrail() {
    try {
      const res = await fetch('/audit');
      const audits = await res.json();
      allAuditsCache = audits;
      
      statAuditsCount.textContent = audits.length;

      // Also get event ledger count
      const evRes = await fetch('/events/ledger');
      const events = await evRes.json();
      statEventsCount.textContent = events.length;

      auditTbody.innerHTML = '';
      if (audits.length === 0) {
        auditTbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted">No audit events recorded yet.</td></tr>';
        return;
      }

      // Show most recent first in table
      [...audits].reverse().forEach(a => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td class="font-mono">${formatDate(a.decision_timestamp || a.timestamp)}</td>
          <td><strong>${a.property_id}</strong></td>
          <td><span class="badge badge-source">${a.source}</span></td>
          <td><span class="badge badge-model">${a.model_used}</span></td>
          <td class="font-mono"><strong>${formatCurrency(a.valuation)}</strong></td>
          <td class="font-mono">${(a.confidence_score * 100).toFixed(1)}%</td>
          <td>${a.reason}</td>
        `;
        auditTbody.appendChild(tr);
      });
    } catch (err) {
      console.error('Failed to load audit trail:', err);
    }
  }

  // Export Audit Trail JSON
  btnExportAudit.addEventListener('click', () => {
    const jsonStr = JSON.stringify(allAuditsCache, null, 2);
    const blob = new Blob([jsonStr], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `valusync_audit_trail_${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    showBanner('success', '📥 Audit Trail JSON exported successfully for underwriting compliance.');
  });

  // Drift Simulation & Retraining Actions
  btnSimDrift.addEventListener('click', async () => {
    try {
      const res = await fetch('/drift/simulate?severity=moderate', { method: 'POST' });
      if (res.ok) {
        showBanner('conflict', '⚡ Macro Drift Injected! Rolling MAE increased and confidence scores penalized.');
        await loadDriftMetrics();
      }
    } catch (err) {
      showBanner('error', 'Failed to simulate drift.');
    }
  });

  btnRetrainModels.addEventListener('click', async () => {
    try {
      showBanner('success', '🔄 Retraining Scikit-Learn models on updated distribution...');
      const res = await fetch('/models/retrain', { method: 'POST' });
      if (res.ok) {
        showBanner('success', '✅ Model Fleet Retrained! Metrics and confidence weights refreshed.');
        await loadModels();
        await loadDriftMetrics();
      }
    } catch (err) {
      showBanner('error', 'Failed to retrain models.');
    }
  });

  // Submit Event Form
  formIngest.addEventListener('submit', async (e) => {
    e.preventDefault();

    const payload = {
      property_id: document.getElementById('input-property-id').value,
      source: document.getElementById('select-source').value,
      timestamp: document.getElementById('input-timestamp').value,
      valuation: parseFloat(document.getElementById('input-valuation').value),
      features: {
        sqft: parseFloat(document.getElementById('input-sqft').value) || 1800,
        bedrooms: parseInt(document.getElementById('input-bedrooms').value) || 3,
        bathrooms: parseFloat(document.getElementById('input-bathrooms').value) || 2,
        condition_score: parseInt(document.getElementById('input-condition').value) || 7,
        year_built: parseInt(document.getElementById('input-year').value) || 1995,
        zip_code: document.getElementById('input-zip').value || '94103'
      }
    };

    try {
      const res = await fetch('/events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const data = await res.json();

      if (res.status === 201) {
        showBanner('success', `✅ <strong>201 Created:</strong> Reconciled to ${formatCurrency(data.valuation)} via ${data.model_used} (${data.reason})`);
        await loadProperties();
        await loadAuditTrail();
      } else if (res.status === 409) {
        showBanner('conflict', `⚠️ <strong>409 Conflict:</strong> ${data.detail || 'Duplicate event rejected'}`);
      } else {
        showBanner('error', `❌ <strong>${res.status} Error:</strong> ${data.detail || 'Failed to process event'}`);
      }
    } catch (err) {
      showBanner('error', `Network error: ${err.message}`);
    }
  });

  // Select Property change
  selectProperty.addEventListener('change', async (e) => {
    currentSelectedPropertyId = e.target.value;
    if (!currentSelectedPropertyId) return;
    try {
      const res = await fetch(`/properties/${currentSelectedPropertyId}`);
      if (res.ok) {
        const state = await res.json();
        renderPropertyState(state);
        await loadTimeTravelHistory(currentSelectedPropertyId);
      }
    } catch (err) {
      console.error(err);
    }
  });

  // Reset Button
  btnResetDb.addEventListener('click', async () => {
    if (confirm('Are you sure you want to reset system state for clean replay?')) {
      try {
        const res = await fetch('/reset', { method: 'POST' });
        if (res.ok) {
          showBanner('success', 'System state reset to clean baseline.');
          await loadModels();
          await loadDriftMetrics();
          await loadProperties();
          await loadAuditTrail();
        }
      } catch (err) {
        showBanner('error', 'Failed to reset system.');
      }
    }
  });

  btnRefreshAudit.addEventListener('click', loadAuditTrail);

  // PRESETS IMPLEMENTATION
  presetMultiSource.addEventListener('click', async () => {
    showBanner('success', '🚀 Streaming multi-source events (Zillow ➔ Realtor ➔ MLS)...');
    
    const events = [
      {
        property_id: "PROP-SF-101",
        source: "Zillow",
        timestamp: "2026-08-16T08:00:00Z",
        valuation: 1150000,
        features: { sqft: 2100, bedrooms: 3, bathrooms: 2.5, condition_score: 7, year_built: 2002, zip_code: "94107" }
      },
      {
        property_id: "PROP-SF-101",
        source: "Realtor",
        timestamp: "2026-08-16T08:30:00Z",
        valuation: 1180000,
        features: { sqft: 2100, bedrooms: 3, bathrooms: 2.5, condition_score: 7, year_built: 2002, zip_code: "94107" }
      },
      {
        property_id: "PROP-SF-101",
        source: "MLS",
        timestamp: "2026-08-16T09:00:00Z",
        valuation: 1210000,
        features: { sqft: 2100, bedrooms: 3, bathrooms: 2.5, condition_score: 8, year_built: 2002, zip_code: "94107" }
      }
    ];

    for (const ev of events) {
      await fetch('/events', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(ev)
      });
      await new Promise(r => setTimeout(r, 400));
    }
    await loadProperties();
    await loadAuditTrail();
  });

  presetDuplicate.addEventListener('click', async () => {
    const ev = {
      property_id: "PROP-DUP-TEST",
      source: "Realtor",
      timestamp: "2026-08-16T10:00:00Z",
      valuation: 850000,
      features: { sqft: 1750, bedrooms: 3, bathrooms: 2, condition_score: 6, year_built: 1990, zip_code: "94110" }
    };

    // First attempt -> 201
    await fetch('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(ev)
    });
    await loadProperties();
    await loadAuditTrail();

    // Second attempt -> 409
    const res2 = await fetch('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(ev)
    });
    const errData = await res2.json();
    showBanner('conflict', `⚠️ <strong>409 Conflict Received:</strong> ${errData.detail}`);
  });

  presetOutOfOrder.addEventListener('click', async () => {
    showBanner('success', '⏳ Sending out-of-order sequence (Newer event at 11:00 first, then older event at 09:00)...');
    
    // Newer event arrives first
    const newerEvent = {
      property_id: "PROP-OUT-OF-ORDER",
      source: "MLS",
      timestamp: "2026-08-16T11:00:00Z",
      valuation: 1350000,
      features: { sqft: 2400, bedrooms: 4, bathrooms: 3, condition_score: 8, year_built: 2012, zip_code: "94114" }
    };
    await fetch('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(newerEvent)
    });

    await new Promise(r => setTimeout(r, 600));

    // Older event arrives later
    const olderEvent = {
      property_id: "PROP-OUT-OF-ORDER",
      source: "MLS",
      timestamp: "2026-08-16T09:00:00Z",
      valuation: 1250000,
      features: { sqft: 2400, bedrooms: 4, bathrooms: 3, condition_score: 6, year_built: 2012, zip_code: "94114" }
    };
    const res = await fetch('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(olderEvent)
    });
    const data = await res.json();
    showBanner('success', `⏳ Out-of-order processed: ${data.reason}`);

    await loadProperties();
    await loadAuditTrail();
  });

  presetConflict.addEventListener('click', async () => {
    showBanner('success', '⚔️ Simulating equal timestamp/confidence conflict between Zillow and MLS...');
    
    // Event 1 from Zillow
    await fetch('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        property_id: "PROP-CONFLICT-01",
        source: "Zillow",
        timestamp: "2026-08-16T12:00:00Z",
        valuation: 900000,
        features: { sqft: 1800, bedrooms: 3, bathrooms: 2, condition_score: 7, year_built: 1998, zip_code: "94103" }
      })
    });

    await new Promise(r => setTimeout(r, 500));

    // Event 2 from MLS with higher historical accuracy at exact same timestamp
    const res2 = await fetch('/events', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        property_id: "PROP-CONFLICT-01",
        source: "MLS",
        timestamp: "2026-08-16T12:00:00Z",
        valuation: 940000,
        features: { sqft: 1800, bedrooms: 3, bathrooms: 2, condition_score: 7, year_built: 1998, zip_code: "94103" }
      })
    });
    const data2 = await res2.json();
    showBanner('success', `⚔️ Conflict resolved: ${data2.reason}`);

    await loadProperties();
    await loadAuditTrail();
  });

  // Initial load
  loadModels();
  loadDriftMetrics();
  loadProperties();
  loadAuditTrail();
});
