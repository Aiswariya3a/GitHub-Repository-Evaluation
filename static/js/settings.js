// Settings: my account (everyone), instructors and system status (admins only).

function showMessage(el, text, tone) {
  el.textContent = text;
  el.className = 'form-message ' + (tone || 'error');
  el.hidden = false;
}

/* ── My account ─────────────────────────────── */

async function changePassword(e) {
  e.preventDefault();
  var msg = document.getElementById('passwordMessage');
  var current = document.getElementById('currentPassword');
  var next = document.getElementById('newPassword');
  var repeat = document.getElementById('repeatPassword');
  if (!current.value || !next.value) return showMessage(msg, 'Fill in your current password and a new one.');
  if (next.value.length < 8) return showMessage(msg, 'The new password needs at least 8 characters.');
  if (next.value !== repeat.value) return showMessage(msg, "The two new passwords don't match.");
  var res = await fetch('/api/auth/change-password', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password: current.value, new_password: next.value }),
  });
  var data = await res.json().catch(function() { return {}; });
  if (!res.ok) return showMessage(msg, data.error || "The password couldn't be changed.");
  current.value = next.value = repeat.value = '';
  var must = document.getElementById('mustChange');
  if (must) { must.remove(); showMessage(msg, 'Password changed. Taking you to Home…', 'success'); setTimeout(function() { location.href = '/'; }, 1200); return; }
  showMessage(msg, 'Password changed.', 'success');
}

/* ── System status (admin) ───────────────────── */

async function refreshStatus() {
  var list = document.getElementById('statusList');
  if (!list) return;
  list.setAttribute('aria-busy', 'true');
  var status = {}, model = {};
  try { status = await (await fetch('/api/system/status')).json(); } catch (_) { status = {}; }
  try { model = await (await fetch('/api/system/model')).json(); } catch (_) { model = {}; }
  list.removeAttribute('aria-busy');
  var dbOk = status.database && status.database.database === 'connected';
  var rows = [
    { ok: !!model.ready, title: model.ready ? 'The AI is ready' : "The AI can't be reached",
      text: model.ready ? 'Evaluations can run. Models: ' + (model.models || []).join(', ') + '.'
                        : 'Evaluations will fail until the Ollama server is running. ' + (model.message || '') },
    { ok: dbOk, title: dbOk ? 'The database is connected' : "The database can't be reached",
      text: dbOk ? 'Sessions, marks and reviews are being saved.' : 'Nothing can be saved until the database is back.' },
  ];
  list.innerHTML = rows.map(function(r) {
    return '<li class="status-item ' + (r.ok ? 'is-ok' : 'is-bad') + '"><span class="status-mark" aria-hidden="true">' + (r.ok ? window.checkIcon : window.alertIcon) +
      '</span><div><strong>' + window.esc(r.title) + '</strong><p>' + window.esc(r.text) + '</p></div></li>';
  }).join('');

  var kv = function(items) {
    return items.map(function(i) { return '<div><dt>' + window.esc(i[0]) + '</dt><dd>' + window.esc(i[1]) + '</dd></div>'; }).join('') || '<div><dd>Not available</dd></div>';
  };
  var o = status.ollama || {}, w = status.worker || {}, sys = status.system || {};
  document.getElementById('configBody').innerHTML = kv([
    ['Ollama address', o.host || '—'], ['Code model', o.code_model || '—'], ['Reasoning model', o.reasoning_model || '—'],
    ['Time limit per AI call', o.timeout ? o.timeout + ' s' : '—'], ['Worker', [w.type, w.mode].filter(Boolean).join(' · ') || '—'],
  ]);
  document.getElementById('runtimeBody').innerHTML = kv([
    ['Python', sys.python_version || '—'], ['Platform', sys.platform || '—'], ['Host name', sys.hostname || '—'],
    ['Server time', sys.server_time ? window.date(sys.server_time) : '—'],
  ]);
  var tc = (status.database && status.database.table_counts) || {};
  document.getElementById('dbTableBody').innerHTML = kv(Object.keys(tc).map(function(k) {
    return [k.replace(/_/g, ' '), Number(tc[k]).toLocaleString()];
  }));
}

/* ── Instructors (admin) ─────────────────────── */

function usersError(text) {
  var el = document.getElementById('usersError');
  if (!el) return;
  el.textContent = text || '';
  el.hidden = !text;
}

async function loadUsers() {
  var body = document.getElementById('usersBody');
  if (!body) return;
  try {
    var res = await fetch('/api/admin/users');
    var data = await res.json().catch(function() { return {}; });
    if (!res.ok) return usersError(data.error || "The list of instructors couldn't be loaded.");
    var users = data.users || [];
    if (!users.length) { body.innerHTML = '<tr><td colspan="6" class="empty-table">No instructors yet. Add one above.</td></tr>'; return; }
    body.innerHTML = users.map(function(u) {
      var admin = u.role_name === 'admin';
      var actions = admin ? '<span class="muted">Admins can’t be disabled</span>'
        : '<div class="row-actions"><button class="table-btn" type="button" data-toggle-user="' + window.esc(u.id) + '">' + (u.is_active ? 'Disable' : 'Enable') + '</button>' +
          '<button class="table-btn" type="button" data-reset-user="' + window.esc(u.id) + '" data-name="' + window.esc(u.display_name || u.email) + '">Reset password</button></div>';
      return '<tr><th scope="row" data-label="Name">' + window.esc(u.display_name || '') + '</th><td data-label="Email">' + window.esc(u.email || '') + '</td>' +
        '<td data-label="Role">' + (admin ? 'Admin' : 'Instructor') + '</td>' +
        '<td data-label="Status"><span class="status-badge ' + (u.is_active ? 'session-active' : 'status-archived') + '">' + (u.is_active ? 'Active' : 'Disabled') + '</span></td>' +
        '<td data-label="Added">' + window.dateShort(u.created_at) + '</td><td class="action-cell">' + actions + '</td></tr>';
    }).join('');
  } catch (err) { usersError(err.message); }
}

async function createInstructor(e) {
  e.preventDefault();
  var email = document.getElementById('inviteEmail'), name = document.getElementById('inviteName'), dept = document.getElementById('inviteDepartment');
  document.getElementById('inviteResult').hidden = true;
  if (!email.value.trim() || !name.value.trim()) return usersError('Enter the instructor’s email and name.');
  usersError('');
  var res = await fetch('/api/admin/users', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: email.value.trim(), display_name: name.value.trim(), department: dept.value.trim() }),
  });
  var data = await res.json().catch(function() { return {}; });
  if (!res.ok) return usersError(data.error || "The account couldn't be created.");
  showTempPassword('Account created for ' + name.value.trim() + '.', data.temporary_password);
  email.value = name.value = dept.value = '';
  loadUsers();
}

function showTempPassword(title, password) {
  document.getElementById('inviteResultTitle').textContent = title;
  document.getElementById('tempPassword').textContent = password || '';
  document.getElementById('inviteResult').hidden = false;
}

async function toggleActive(userId) {
  var res = await fetch('/api/admin/users/' + userId + '/toggle-active', { method: 'POST' });
  if (!res.ok) { var d = await res.json().catch(function() { return {}; }); return usersError(d.error || "That change couldn't be saved."); }
  loadUsers();
}

async function resetPassword(userId, name) {
  var ok = await window.confirmAction('They’ll get a temporary password and must choose a new one when they next sign in.', 'Reset ' + name + '’s password?');
  if (!ok) return;
  var res = await fetch('/api/admin/users/' + userId + '/reset-password', { method: 'POST' });
  var data = await res.json().catch(function() { return {}; });
  if (!res.ok) return usersError(data.error || "The password couldn't be reset.");
  showTempPassword('Password reset for ' + name + '.', data.temporary_password);
  loadUsers();
}

document.addEventListener('DOMContentLoaded', function() {
  document.getElementById('passwordForm').addEventListener('submit', changePassword);
  if (document.getElementById('mustChange')) document.getElementById('currentPassword').focus();
  var invite = document.getElementById('inviteForm');
  if (invite) { invite.addEventListener('submit', createInstructor); refreshStatus(); loadUsers(); }
  var users = document.getElementById('usersBody');
  if (users) users.addEventListener('click', function(e) {
    var t = e.target.closest('[data-toggle-user]');
    if (t) return toggleActive(t.dataset.toggleUser);
    t = e.target.closest('[data-reset-user]');
    if (t) resetPassword(t.dataset.resetUser, t.dataset.name);
  });
});
