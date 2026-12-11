// Criterion and group names are sometimes stored as keys ("code_comments"): show them as words.
window.plainName = function(s) {
    s = String(s || '');
    if (!/^[a-z0-9]+(_[a-z0-9]+)+$|^[a-z0-9]+$/.test(s)) return s;
    s = s.replace(/_/g, ' ');
    return s.charAt(0).toUpperCase() + s.slice(1);
};
// Small inline icons, so state is never shown with a text character.
window.checkIcon = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
window.alertIcon = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M12 7v6" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="17" r="1.4" fill="currentColor"/></svg>';
// Shared utilities — loaded before other JS files
window.esc = function(v) {
    return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
};

window.date = function(v) {
    return v ? new Intl.DateTimeFormat(undefined, {dateStyle:'medium', timeStyle:'short'}).format(new Date(v)) : 'Never';
};

window.dateShort = function(v) {
    return v ? new Intl.DateTimeFormat(undefined, {dateStyle:'medium'}).format(new Date(v)) : '—';
};

window.when = function(v) {
    return v ? new Intl.RelativeTimeFormat(undefined, {numeric:'auto'}).format(Math.round((new Date(v) - Date.now()) / 60000), 'minute') : '—';
};

// "1 file", "2 files": counts in the UI always agree with their noun.
window.plural = function(n, one, many) {
    n = Number(n || 0);
    return n + ' ' + (n === 1 ? one : (many || one + 's'));
};

// One wording for "what to do next" with a session, used on Home, Sessions and the session page.
window.sessionNextStep = function(s) {
    var total = Number(s.repository_count || 0), done = Number(s.evaluated_count || 0);
    var running = Number(s.running_count || 0), waiting = Number(s.awaiting_review || 0);
    if (!total) return { text: 'Add students’ repositories', tone: '' };
    if (running) return { text: window.plural(running, 'evaluation') + ' running', tone: 'is-info' };
    if (done < total) return { text: window.plural(total - done, 'repository', 'repositories') + ' to evaluate', tone: '' };
    if (waiting) return { text: window.plural(waiting, 'mark') + ' to review', tone: 'is-warn' };
    return { text: 'All marks final', tone: 'is-ok' };
};

// Small "⋯" menus: <button data-menu aria-controls="id"> + <div role="menu" id="id" hidden>.
document.addEventListener('click', function(e) {
    var trigger = e.target.closest('[data-menu]');
    document.querySelectorAll('[data-menu][aria-expanded="true"]').forEach(function(b) {
        if (b === trigger) return;
        b.setAttribute('aria-expanded', 'false');
        var m = document.getElementById(b.getAttribute('aria-controls')); if (m) m.hidden = true;
    });
    if (!trigger) return;
    e.preventDefault();
    var menu = document.getElementById(trigger.getAttribute('aria-controls'));
    if (!menu) return;
    var open = menu.hidden;
    menu.hidden = !open;
    trigger.setAttribute('aria-expanded', String(open));
    if (open) { var first = menu.querySelector('a,button'); if (first) first.focus(); }
});
document.addEventListener('keydown', function(e) {
    if (e.key !== 'Escape') return;
    var open = document.querySelector('[data-menu][aria-expanded="true"]');
    if (!open) return;
    open.setAttribute('aria-expanded', 'false');
    var m = document.getElementById(open.getAttribute('aria-controls')); if (m) m.hidden = true;
    open.focus();
});
window.dotsIcon = '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="12" r="2"/></svg>';

window.toast = function(message, tone) {
    if (tone === undefined) tone = 'success';
    const item = document.createElement('div');
    item.className = 'toast ' + tone;
    item.innerHTML = '<span aria-hidden="true">' + (tone === 'success' ? window.checkIcon : window.alertIcon) + '</span><p>' + message + '</p>';
    document.getElementById('toastStack').appendChild(item);
    requestAnimationFrame(function() { item.classList.add('show'); });
    setTimeout(function() { item.classList.remove('show'); setTimeout(function() { item.remove(); }, 250); }, 3500);
};

window.confirmAction = function(message, title) {
    if (title === undefined) title = 'Confirm action';
    document.getElementById('confirmTitle').textContent = title;
    document.getElementById('confirmMessage').textContent = message;
    document.getElementById('confirmDialog').showModal();
    return new Promise(function(resolve) { window.confirmationResolver = resolve; });
};

window.resolveConfirmation = function(value) {
    document.getElementById('confirmDialog').close();
    if (window.confirmationResolver) window.confirmationResolver(value);
    window.confirmationResolver = null;
};

window.statusTone = function(s) {
    return 'status-' + String(s).toLowerCase().replaceAll(' ', '-');
};

window.empty = function(title, text) {
    return '<div class="polished-empty"><strong>' + title + '</strong><p>' + text + '</p></div>';
};

// --- Theme Toggle ---
(function() {
    var theme = localStorage.getItem('theme');
    if (theme === 'light') {
        document.documentElement.setAttribute('data-theme', 'light');
    }
    updateAriaLabel();
})();

function updateAriaLabel() {
    var btn = document.querySelector('.theme-toggle');
    if (!btn) return;
    var isLight = document.documentElement.getAttribute('data-theme') === 'light';
    btn.setAttribute('aria-label', isLight ? 'Switch to Dark Mode' : 'Switch to Light Mode');
}

window.toggleTheme = function() {
    var html = document.documentElement;
    var btn = document.querySelector('.theme-toggle');
    var isLight = html.getAttribute('data-theme') === 'light';

    if (isLight) {
        html.removeAttribute('data-theme');
        localStorage.setItem('theme', 'dark');
        spawnStars(btn);
    } else {
        html.setAttribute('data-theme', 'light');
        localStorage.setItem('theme', 'light');
    }

    updateAriaLabel();
};

function spawnStars(btn) {
    if (!btn) return;
    var existing = btn.querySelectorAll('.theme-star');
    for (var i = 0; i < existing.length; i++) existing[i].remove();
    for (var j = 0; j < 4; j++) {
        var star = document.createElement('span');
        star.className = 'theme-star';
        star.style.left = (20 + Math.random() * 60) + '%';
        star.style.top = (10 + Math.random() * 60) + '%';
        star.style.animationDelay = (Math.random() * 0.15) + 's';
        star.style.width = star.style.height = (2 + Math.random() * 2) + 'px';
        btn.appendChild(star);
        setTimeout(function(s) { if (s && s.parentNode) s.remove(); }, 700 + Math.random() * 300, star);
    }
}

document.addEventListener('keydown', function(e) {
    if (e.key === 't' && (e.ctrlKey || e.metaKey) && e.shiftKey) {
        e.preventDefault();
        toggleTheme();
    }
});
