let statusCache = null;

async function refreshStatus() {
  const app = document.getElementById('adminApp');
  if (app) app.style.opacity = '0.45';
  try {
    const res = await fetch('/api/system/status');
    statusCache = await res.json();
    renderStatus(statusCache);
  } catch (e) {
    window.toast('Failed to load system status: ' + e.message, 'error');
  } finally {
    if (app) app.style.opacity = '1';
  }
}

function renderStatus(d) {
  renderHealthCards(d);
  renderDbTable(d);
  renderConfig(d);
  renderRuntime(d);
}

function renderHealthCards(d) {
  const dbOk = d.database && d.database.database === 'connected';
  const dbCount = d.database && d.database.table_counts
    ? Object.values(d.database.table_counts).reduce((a, b) => a + b, 0) : 0;
  const healthCards = [
    {
      icon: 'DB',
      value: dbOk ? 'Connected' : 'Error',
      label: 'Database',
      status: dbOk ? 'green' : 'red',
      detail: dbCount + ' rows across ' + (d.database && d.database.table_counts ? Object.keys(d.database.table_counts).length : 0) + ' tables',
      spark: true,
    },
    {
      icon: 'WR',
      value: d.worker ? d.worker.type.split(' ')[0] : '—',
      label: 'Worker',
      status: 'violet',
      detail: d.worker ? d.worker.mode : '—',
      spark: false,
    },
    {
      icon: 'AI',
      value: d.ollama && d.ollama.code_model ? d.ollama.code_model.split(':')[0] : '—',
      label: 'AI Model',
      status: 'blue',
      detail: d.ollama ? (d.ollama.reasoning_model || '').split(':')[0] + ' (reasoning)' : '—',
      spark: false,
    },
    {
      icon: 'ST',
      value: formatBytes(dbCount * 512),
      label: 'Est. Storage',
      status: 'amber',
      detail: dbCount + ' records',
      spark: true,
    },
  ];
  document.getElementById('healthCards').innerHTML = healthCards.map(h => `
    <article class="admin-card ${h.status}">
      <div class="admin-card-top"><div class="admin-card-icon">${h.icon}</div></div>
      <div class="admin-card-value">${h.value}</div>
      <div class="admin-card-label">${h.label}</div>
      <div class="admin-card-detail">${h.detail}</div>
      ${h.spark ? '<div class="admin-spark"><b></b><b></b><b></b><b></b><b></b></div>' : ''}
    </article>
  `).join('');
}

function renderDbTable(d) {
  const tc = d.database && d.database.table_counts ? d.database.table_counts : {};
  const keys = Object.keys(tc);
  const maxVal = Math.max(...Object.values(tc), 1);
  const badge = document.getElementById('dbStatusBadge');
  if (badge) {
    const ok = d.database && d.database.database === 'connected';
    badge.textContent = ok ? 'Connected' : 'Disconnected';
    badge.className = 'admin-badge ' + (ok ? 'badge-ok' : 'badge-err');
  }
  document.getElementById('dbTableBody').innerHTML = keys.length
    ? keys.map(k => {
        const pct = (tc[k] / maxVal) * 100;
        return `<div class="admin-table-row"><span class="admin-table-name">${k.replace(/_/g, ' ')}</span><div class="admin-table-track"><span style="width:${Math.max(pct, 2)}%"></span></div><span class="admin-table-count">${tc[k].toLocaleString()}</span></div>`;
      }).join('')
    : '<p class="admin-empty">No table data available.</p>';
}

function renderConfig(d) {
  const items = [];
  if (d.ollama && d.ollama.host) {
    items.push({ key: 'Ollama Host', val: d.ollama.host });
    items.push({ key: 'Code Model', val: d.ollama.code_model || '—' });
    items.push({ key: 'Reasoning Model', val: d.ollama.reasoning_model || '—' });
    items.push({ key: 'Inference Timeout', val: (d.ollama.timeout || '—') + 's' });
  }
  if (d.worker) {
    items.push({ key: 'Worker Type', val: d.worker.type || '—' });
    items.push({ key: 'Execution Mode', val: d.worker.mode || '—' });
  }
  if (!items.length) items.push({ key: 'Config', val: 'No runtime configuration detected.' });
  document.getElementById('configBody').innerHTML = items.map(i =>
    `<div class="admin-config-row"><span class="admin-config-key">${i.key}</span><span class="admin-config-val">${i.val}</span></div>`
  ).join('');
}

function renderRuntime(d) {
  const sys = d.system || {};
  const items = [
    { key: 'Python', val: sys.python_version || '—' },
    { key: 'Platform', val: sys.platform || '—' },
    { key: 'Hostname', val: sys.hostname || '—' },
    { key: 'Server Time', val: sys.server_time ? new Date(sys.server_time).toLocaleString() : '—' },
  ];
  document.getElementById('runtimeBody').innerHTML = items.map(i =>
    `<div class="admin-config-row"><span class="admin-config-key">${i.key}</span><span class="admin-config-val">${i.val}</span></div>`
  ).join('') + '<p class="admin-uptime-hint">Server time is reported in local timezone.</p>';
}

function formatBytes(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / 1048576).toFixed(1) + ' MB';
}

function loadAudit() {
  var actionFilter = document.getElementById('auditActionFilter');
  var sessionFilter = document.getElementById('auditSessionFilter');
  var errorEl = document.getElementById('auditError');
  var body = document.getElementById('auditBody');
  if (!body) return;
  var params = new URLSearchParams();
  var action = actionFilter ? actionFilter.value : '';
  var session = sessionFilter ? sessionFilter.value : '';
  if (action) params.set('action', action);
  if (session) params.set('session_id', session);
  fetch('/api/audit?' + params.toString()).then(function(r) { return r.json(); }).then(function(data) {
    var logs = data.logs || [];
    if (logs.length === 0) { body.innerHTML = '<tr><td colspan="6" class="empty-table">No audit log entries found</td></tr>'; return; }
    var sessionSet = new Set();
    var actionSet = new Set();
    body.innerHTML = logs.map(function(e) {
      sessionSet.add(e.session_id);
      actionSet.add(e.action);
      var cls = { auto_queued: 'badge-blue', review_started: 'badge-green', review_completed: 'badge-green', score_override: 'badge-orange' }[e.action] || 'badge-gray';
      return '<tr><td class="cell-timestamp">' + new Date(e.created_at).toLocaleString() + '</td>' +
        '<td>' + window.esc(e.session_name || e.session_id) + '</td>' +
        '<td>' + (e.roll_number ? window.esc(e.roll_number) : '&mdash;') + '</td>' +
        '<td><span class="audit-action-badge ' + cls + '">' + window.esc(e.action.replace(/_/g, ' ')) + '</span></td>' +
        '<td>' + window.esc(e.performed_by) + '</td>' +
        '<td class="cell-details">' +
        (e.old_value ? '<span class="audit-old">' + window.esc(e.old_value) + '</span> \u2192 ' : '') +
        (e.new_value ? '<span class="audit-new">' + window.esc(e.new_value) + '</span>' : '') +
        (e.reasoning ? '<p class="audit-reason-sm">' + window.esc(e.reasoning) + '</p>' : '') +
        '</td></tr>';
    }).join('');
    if (sessionFilter) {
      var currentSess = sessionFilter.value;
      sessionFilter.innerHTML = '<option value="">All sessions</option>' + Array.from(sessionSet).sort().map(function(s) {
        return '<option value="' + s + '" ' + (s === currentSess ? 'selected' : '') + '>' + window.esc(s.slice(0,8)) + '</option>';
      }).join('');
    }
    if (actionFilter) {
      var currentAction = actionFilter.value;
      actionFilter.innerHTML = '<option value="">All actions</option>' + Array.from(actionSet).sort().map(function(a) {
        return '<option value="' + a + '" ' + (a === currentAction ? 'selected' : '') + '>' + window.esc(a.replace(/_/g, ' ')) + '</option>';
      }).join('');
    }
  }).catch(function(err) { if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.message; } });
}

/* ── User Management ─────────────────────────── */

async function loadUsers() {
  var errorEl = document.getElementById('usersError');
  var body = document.getElementById('usersBody');
  if (!body) return;
  try {
    var res = await fetch('/api/admin/users');
    if (!res.ok) {
      var err = await res.json();
      if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.error || 'Failed to load users.'; }
      return;
    }
    var data = await res.json();
    var users = data.users || [];
    if (users.length === 0) {
      body.innerHTML = '<tr><td colspan="6" class="empty-table">No users found.</td></tr>';
      return;
    }
    body.innerHTML = users.map(function(u) {
      var roleBadge = u.role_name === 'admin'
        ? '<span class="audit-action-badge badge-blue">Admin</span>'
        : '<span class="audit-action-badge badge-green">Instructor</span>';
      var statusBadge = u.is_active
        ? '<span class="audit-action-badge badge-green">Active</span>'
        : '<span class="audit-action-badge badge-gray">Disabled</span>';
      var createdDate = u.created_at ? new Date(u.created_at).toLocaleDateString() : '—';
      var actions = '';
      if (u.role_name === 'admin') {
        actions = '<span class="settings-copy" style="font-size:0.78rem">(cannot disable)</span>';
      } else {
        var toggleLabel = u.is_active ? 'Disable' : 'Enable';
        actions = '<button class="secondary-btn" onclick="toggleActive(\'' + u.id + '\', ' + u.is_active + ')">' + toggleLabel + '</button> '
          + '<button class="secondary-btn" onclick="resetPassword(\'' + u.id + '\')">Reset Password</button>';
      }
      return '<tr><td>' + window.esc(u.display_name || '') + '</td>'
        + '<td>' + window.esc(u.email || '') + '</td>'
        + '<td>' + roleBadge + '</td>'
        + '<td>' + statusBadge + '</td>'
        + '<td>' + createdDate + '</td>'
        + '<td class="action-cell">' + actions + '</td></tr>';
    }).join('');
  } catch (err) {
    if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.message; }
  }
}

async function createInstructor() {
  var email = document.getElementById('inviteEmail');
  var name = document.getElementById('inviteName');
  var dept = document.getElementById('inviteDepartment');
  var errorEl = document.getElementById('usersError');
  var resultEl = document.getElementById('inviteResult');
  var tempPw = document.getElementById('tempPassword');
  if (!email.value.trim() || !name.value.trim()) {
    if (errorEl) { errorEl.hidden = false; errorEl.textContent = 'Email and display name are required.'; }
    return;
  }
  if (errorEl) errorEl.hidden = true;
  if (resultEl) resultEl.hidden = true;
  try {
    var res = await fetch('/api/admin/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: email.value.trim(),
        display_name: name.value.trim(),
        department: dept.value.trim(),
      }),
    });
    if (res.ok) {
      var data = await res.json();
      if (tempPw) tempPw.textContent = data.temporary_password;
      if (resultEl) resultEl.hidden = false;
      email.value = '';
      name.value = '';
      dept.value = '';
      loadUsers();
    } else {
      var err = await res.json();
      if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.error || 'Failed to create user.'; }
    }
  } catch (err) {
    if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.message; }
  }
}

async function toggleActive(userId, currentlyActive) {
  var errorEl = document.getElementById('usersError');
  try {
    var res = await fetch('/api/admin/users/' + userId + '/toggle-active', { method: 'POST' });
    if (res.ok) {
      loadUsers();
    } else {
      var err = await res.json();
      if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.error || 'Failed to toggle user status.'; }
    }
  } catch (err) {
    if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.message; }
  }
}

async function resetPassword(userId) {
  if (!window.confirmAction) {
    if (!confirm('Reset password for this user? They will need to change on next login.')) return;
  } else {
    var confirmed = await new Promise(function(resolve) {
      window.confirmAction(
        'Reset Password',
        'Reset password for this user? They will need to change on next login.',
        resolve,
      );
    });
    if (!confirmed) return;
  }
  var errorEl = document.getElementById('usersError');
  try {
    var res = await fetch('/api/admin/users/' + userId + '/reset-password', { method: 'POST' });
    if (res.ok) {
      var data = await res.json();
      var tempPw = document.getElementById('tempPassword');
      if (tempPw) tempPw.textContent = data.temporary_password;
      var resultEl = document.getElementById('inviteResult');
      if (resultEl) resultEl.hidden = false;
      loadUsers();
    } else {
      var err = await res.json();
      if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.error || 'Failed to reset password.'; }
    }
  } catch (err) {
    if (errorEl) { errorEl.hidden = false; errorEl.textContent = err.message; }
  }
}

document.addEventListener('DOMContentLoaded', function() {
  refreshStatus();
  loadAudit();
  loadUsers();
  var af = document.getElementById('auditActionFilter');
  var sf = document.getElementById('auditSessionFilter');
  if (af) af.addEventListener('change', loadAudit);
  if (sf) sf.addEventListener('change', loadAudit);
});