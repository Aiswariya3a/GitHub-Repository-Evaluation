// Sessions list (/sessions), Home (/) and the shared "New session" dialog.

// --- New session dialog (Home and Sessions) ---
document.addEventListener('DOMContentLoaded', function() {
    var sessionDialog = document.getElementById('sessionDialog');
    if (!sessionDialog) return;
    var newSetup = null;
    var sessionName = document.getElementById('sessionName');
    var sessionDescription = document.getElementById('sessionDescription');
    var formError = document.getElementById('formError');
    var sessionRubric = document.getElementById('sessionRubric');

    window.openSessionDialog = function() {
        document.getElementById('sessionForm').reset();
        newSetup = window.AssignmentSetup.mount(document.getElementById('newSessionSetup'), 'new');
        if (formError) formError.textContent = '';
        sessionDialog.showModal();
    };

    async function loadRubrics() {
        var items = await fetch('/api/rubrics').then(function(r) { return r.json(); });
        sessionRubric.innerHTML = items.map(function(x) {
            return '<option value="' + x.version_id + '" ' + (x.is_default ? 'selected' : '') + '>' +
                window.esc(x.name) + ' · v' + x.version + (x.rubric_type === 'System' ? ' (built in)' : '') + '</option>';
        }).join('');
    }

    window.duplicateSelectedRubric = async function() {
        var selected = sessionRubric.options[sessionRubric.selectedIndex];
        var r = await fetch('/api/rubrics/versions/' + sessionRubric.value + '/duplicate', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: selected.text.split(' · ')[0] + ' (copy)' })
        });
        var d = await r.json();
        if (!r.ok) { window.toast(window.esc(d.error || 'The copy could not be made.'), 'error'); return; }
        await loadRubrics();
        sessionRubric.value = d.version_id;
        window.toast('Editable copy created. You can change it under Rubrics.');
    };

    document.getElementById('sessionForm').addEventListener('submit', async function(event) {
        event.preventDefault();
        var button = event.submitter;
        button.disabled = true;
        var response = await fetch('/api/sessions', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: sessionName.value, description: sessionDescription.value, rubric_version_id: sessionRubric.value,
                settings: newSetup ? newSetup.read() : null })
        });
        var data = await response.json();
        button.disabled = false;
        if (!response.ok) { formError.textContent = data.error || 'The session could not be created.'; return; }
        location.href = '/sessions/' + data.id;
    });

    loadRubrics();
    // "New session" links elsewhere point here with ?new=1: open the dialog straight away.
    var params = new URLSearchParams(location.search);
    if (params.has('new')) {
        history.replaceState(null, '', location.pathname + location.hash);
        window.openSessionDialog();
    }
});

// --- Sessions list ---
document.addEventListener('DOMContentLoaded', function() {
    if (!document.getElementById('activeSessions')) return;

    function sessionCard(item) {
        var total = Number(item.repository_count || 0);
        var done = Number(item.evaluated_count || 0);
        var pct = total ? Math.round(done / total * 100) : 0;
        var average = item.average_mark == null ? null : Number(item.average_mark);
        var next = window.sessionNextStep(item);
        var menuId = 'sessionMenu-' + item.id;
        var name = window.esc(item.name);
        return '<article class="session-card new-session-card">' +
            '<div class="card-top"><span class="status-badge ' + window.statusTone(item.status) + '">' + window.esc(item.status) + '</span>' +
            '<span class="muted">Created ' + window.dateShort(item.created_at) + '</span>' +
            '<div class="card-menu"><button type="button" class="icon-btn menu-btn" data-menu aria-haspopup="menu" aria-expanded="false" aria-controls="' + menuId + '" aria-label="More actions for ' + name + '">' + window.dotsIcon + '</button>' +
            '<div class="menu-list" role="menu" id="' + menuId + '" hidden>' +
            (done ? '<a role="menuitem" href="/sessions/' + item.id + '/marks.xlsx">Download marks (Excel)</a><a role="menuitem" href="/sessions/' + item.id + '/report">Download PDF report</a>' : '') +
            '<button type="button" role="menuitem" class="delete-btn is-danger" data-delete-session="' + item.id + '" data-name="' + name + '" aria-label="Delete session ' + name + '">Delete session…</button></div></div></div>' +
            '<h3><a class="session-card-link" href="/sessions/' + item.id + '">' + name + '</a></h3>' +
            '<p class="session-card-rubric">Rubric: ' + window.esc(item.rubric_name || 'none') + '</p>' +
            '<p class="session-card-next ' + next.tone + '">' + next.text + '</p>' +
            '<dl class="session-card-facts"><div><dt>Evaluated</dt><dd>' + done + ' of ' + total + '</dd></div>' +
            '<div><dt>Class average</dt><dd>' + (average === null ? '—' : average.toFixed(1) + '<small>/20</small>') + '</dd></div></dl>' +
            (pct < 100 && total ? '<div class="progress-bar" role="img" aria-label="' + pct + '% evaluated"><span style="width:' + pct + '%"></span></div>' : '') +
            '<div class="card-footer"><span>Updated ' + window.dateShort(item.updated_at) + '</span></div></article>';
    }

    document.addEventListener('click', function(e) {
        var b = e.target.closest('[data-delete-session]');
        if (b) window.deleteSession(b.dataset.deleteSession, b.dataset.name);
    });

    window.deleteSession = async function(id, name) {
        if (!await window.confirmAction('Its repositories, marks and reviews are deleted too. This can’t be undone.', 'Delete “' + name + '”?')) return;
        var r = await fetch('/api/sessions/' + id, { method: 'DELETE' });
        if (!r.ok) { var d = await r.json().catch(function() { return {}; }); window.toast(window.esc(d.error || 'The session could not be deleted.'), 'error'); return; }
        window.toast('Session deleted');
        loadSessions();
    };

    async function loadSessions() {
        try {
            var response = await fetch('/api/sessions');
            if (!response.ok) throw new Error('Sessions could not be loaded.');
            var items = await response.json();
            var groups = { Active: [], Completed: [] };
            items.forEach(function(item) { (item.status === 'Completed' ? groups.Completed : groups.Active).push(item); });
            Object.keys(groups).forEach(function(status) {
                var list = groups[status];
                document.getElementById(status.toLowerCase() + 'Count').textContent = list.length;
                document.getElementById(status.toLowerCase() + 'Sessions').innerHTML = list.length
                    ? list.map(sessionCard).join('')
                    : '<div class="empty-card">' + (status === 'Active' ? 'No active sessions. Start one with “New session”.' : 'Sessions you mark as completed appear here.') + '</div>';
            });
            var repos = items.reduce(function(n, x) { return n + Number(x.repository_count || 0); }, 0);
            var waiting = items.reduce(function(n, x) { return n + Number(x.awaiting_review || 0); }, 0);
            document.getElementById('dashboardStats').innerHTML = items.length
                ? window.plural(groups.Active.length, 'active session') + ' · ' + groups.Completed.length + ' completed · ' + window.plural(repos, 'repository', 'repositories') +
                  (waiting ? ' · <a href="/reviews">' + window.plural(waiting, 'mark') + ' to review</a>' : '')
                : 'No sessions yet. A session is one assignment: create one to start marking.';
        } catch (error) {
            var box = document.getElementById('dashboardError');
            box.hidden = false; box.textContent = error.message;
        }
    }
    loadSessions();
});

// --- Home: the instructor's to-do list ---
document.addEventListener('DOMContentLoaded', function() {
    var reviewList = document.getElementById('reviewList');
    if (!reviewList) return;

    var POLL_MS = 15000;
    var pollTimer = null;
    var BANDS = [
        { key: 'strong', label: 'Strong', range: '16 – 20', tone: 'is-strong' },
        { key: 'track', label: 'On track', range: '12 – 15.9', tone: 'is-track' },
        { key: 'review', label: 'Borderline', range: '8 – 11.9', tone: 'is-borderline' },
        { key: 'low', label: 'At risk', range: 'below 8', tone: 'is-risk' }
    ];
    var plural = window.plural;

    function el(id) { return document.getElementById(id); }
    function repoName(url) {
        var parts = String(url || '').replace(/\.git$/, '').split('/').filter(Boolean);
        return parts.length >= 4 ? parts.slice(-2).join('/') : String(url || '');
    }
    function pct(v) { return v == null ? null : Math.round(Number(v) * 100); }
    function ago(v) {
        if (!v) return '';
        var s = Math.max(0, (Date.now() - new Date(v).getTime()) / 1000);
        if (s < 60) return 'just now';
        if (s < 3600) return Math.floor(s / 60) + ' min ago';
        if (s < 86400) return plural(Math.floor(s / 3600), 'hour') + ' ago';
        if (s < 86400 * 7) return plural(Math.floor(s / 86400), 'day') + ' ago';
        return window.dateShort(v);
    }
    function repoHref(x) { return '/sessions/' + x.session_id + '/repositories/' + x.id; }
    function reviewHref(x) { return repoHref(x) + '?tab=review'; }
    function chip(text, tone) { return '<span class="db-chip ' + tone + '">' + window.esc(text) + '</span>'; }
    // Rubric criterion names are sometimes stored as keys ("coding_standards").
    function criterionLabel(name) {
        var text = String(name || '').replace(/_/g, ' ').trim();
        return text ? text.charAt(0).toUpperCase() + text.slice(1).toLowerCase() : 'a criterion';
    }
    // One chip per row: why this mark is waiting.
    function reasonChip(x) {
        if (x.rubric_mismatch) return chip('Needs re-evaluation', 'is-risk');
        if (x.review_status === 'in_review') return chip('Review started', 'is-info');
        if (x.weakest_not_evaluated) return chip('Not scored: ' + criterionLabel(x.weakest_name), 'is-warn');
        var p = pct(x.weakest_confidence);
        if (p == null) return '';
        return chip('AI unsure: ' + criterionLabel(x.weakest_name), p < 60 ? 'is-warn' : 'is-quiet');
    }
    function scoreText(v) {
        return v == null ? '<span class="db-score is-none">No AI mark</span>'
                         : '<span class="db-score"><strong>' + Number(v).toFixed(1) + '</strong> / 20</span>';
    }
    function row(href, title, meta, trail) {
        return '<li><a class="db-row" href="' + href + '"><span class="db-row-main"><strong>' + title + '</strong>' +
            '<span>' + meta + '</span></span><span class="db-row-trail">' + trail + '</span></a></li>';
    }
    function empty(text, actionHref, actionLabel) {
        return '<li class="db-empty"><p>' + text + '</p>' +
            (actionHref ? '<a class="db-link" href="' + actionHref + '">' + actionLabel + '</a>' : '') + '</li>';
    }

    function renderSummary(d) {
        var m = d.metrics, waiting = d.review_total, running = Number(m.running_count || 0);
        var parts = [];
        if (!m.session_count) parts.push('Create a session to start marking an assignment.');
        else if (waiting) parts.push(plural(waiting, 'mark') + (waiting === 1 ? ' is' : ' are') + ' waiting for your review.');
        else parts.push('Nothing is waiting for your review.');
        if (running) parts.push(plural(running, 'evaluation') + (running === 1 ? ' is' : ' are') + ' running.');
        el('dbSummary').textContent = parts.join(' ');
        var how = el('howItWorks');
        if (how && (!m.session_count || localStorage.getItem('howItWorksHidden') !== '1')) how.hidden = false;
    }

    function renderReview(d) {
        var items = d.review_queue || [];
        el('reviewCount').textContent = d.review_total;
        reviewList.removeAttribute('aria-busy');
        el('reviewFoot').hidden = !items.length;
        if (!items.length) {
            reviewList.innerHTML = empty('Nothing to review. Marks the AI is unsure about appear here on their own.');
            return;
        }
        el('reviewNext').href = reviewHref(items[0]);
        reviewList.innerHTML = items.map(function(x) {
            var meta = window.esc(repoName(x.repo_url)) + ' · ' + window.esc(x.session_name);
            return row(reviewHref(x), window.esc(x.roll_number), meta, scoreText(x.normalized_to_20) + reasonChip(x));
        }).join('');
        if (d.review_total > items.length) {
            reviewList.innerHTML += '<li class="db-more"><a href="/reviews">' + plural(d.review_total - items.length, 'more mark') + ' to review</a></li>';
        }
    }

    function renderProgress(d) {
        var m = d.metrics, dist = d.score_distribution || {};
        var total = Number(m.repository_count || 0), done = Number(m.evaluated_count || 0);
        var running = Number(m.running_count || 0), failed = Number(m.failed_count || 0);
        var notYet = Math.max(0, total - done - running - failed);
        var scored = Number(m.scored_count || 0), imported = Number(dist.unscored || 0);
        var facts = [
            ['Students', total],
            ['Marked by the AI', scored],
        ];
        if (imported) facts.push(['Imported, no AI mark', imported]);
        if (notYet) facts.push(['Not evaluated yet', notYet]);
        if (running) facts.push(['Evaluating now', running]);
        if (failed) facts.push(['Failed', failed]);
        facts.push(['Class average', scored ? Number(m.average_health).toFixed(1) + ' / 20' : '—']);
        el('progressFacts').innerHTML = facts.map(function(f) {
            return '<div><dt>' + f[0] + '</dt><dd' + (f[0] === 'Failed' ? ' class="is-risk"' : '') + '>' + f[1] + '</dd></div>';
        }).join('');
        el('scoreBands').innerHTML = scored ? BANDS.map(function(b) {
            var n = Number(dist[b.key] || 0);
            return '<li class="' + b.tone + '"><span class="db-band-label">' + b.label + ' <span>' + b.range + '</span></span>' +
                '<span class="db-band-bar" aria-hidden="true"><i style="width:' + (n / scored * 100) + '%"></i></span><strong>' + n + '</strong></li>';
        }).join('') : '<li class="db-empty"><p>No AI marks yet.</p></li>';
        el('importedNote').hidden = !imported;
        el('importedNote').textContent = imported ? plural(imported, 'student') + ' imported from older reports ' + (imported === 1 ? 'has' : 'have') + ' no AI mark and ' + (imported === 1 ? 'is' : 'are') + ' left out of the bands and the average.' : '';
    }

    function renderSimilarity(d) {
        var items = d.similarity_alerts || [];
        el('similarityCard').hidden = !items.length;
        if (!items.length) return;
        el('similarityCount').textContent = d.similarity_total;
        el('similarityList').innerHTML = items.map(function(x) {
            return row('/sessions/' + x.session_id, window.esc(x.roll1) + ' and ' + window.esc(x.roll2),
                window.esc(x.session_name), chip(pct(x.similarity) + '% alike', 'is-warn'));
        }).join('');
    }

    function attentionTrail(x) {
        if (x.evaluation_status === 'Failed') return chip('Failed', 'is-risk');
        if (x.evaluation_status === 'Evaluating') return chip('Evaluating · ' + Number(x.progress_pct || 0) + '%', 'is-info');
        if (x.rubric_mismatch) return chip('Needs re-evaluation', 'is-risk');
        return scoreText(x.normalized_to_20) + chip(plural(Number(x.unevaluated_count || 0), 'criterion', 'criteria') + ' not scored', 'is-warn');
    }

    function renderAttention(d) {
        var items = d.attention || [];
        el('attentionCount').textContent = d.attention_total;
        el('attentionList').innerHTML = items.length ? items.map(function(x) {
            var meta = window.esc(repoName(x.repo_url)) + ' · ' + window.esc(x.session_name) + ' · ' + ago(x.updated_at);
            var href = x.evaluation_status === 'Completed' ? reviewHref(x) : repoHref(x);
            return row(href, window.esc(x.roll_number), meta, attentionTrail(x));
        }).join('') : empty('All clear: nothing failed, nothing is running, and every mark covers the whole rubric.');
        if (d.attention_total > items.length) {
            el('attentionList').innerHTML += '<li class="db-more">' + plural(d.attention_total - items.length, 'more repository', 'more repositories') + '</li>';
        }
    }

    function renderSessions(d) {
        var items = d.sessions || [];
        if (!items.length) {
            el('recentSessions').innerHTML = '<ul class="db-list">' + empty('No sessions yet. A session is one assignment marked against one rubric.') + '</ul>';
            return;
        }
        el('recentSessions').innerHTML = '<table class="db-table stack-table"><thead><tr><th scope="col">Session</th>' +
            '<th scope="col">Evaluated</th><th scope="col">Status</th><th scope="col">Next step</th></tr></thead><tbody>' +
            items.map(function(s) {
                var p = s.repository_count ? Math.round(s.evaluated_count / s.repository_count * 100) : 0;
                var next = window.sessionNextStep(s);
                return '<tr><th scope="row" data-label="Session"><a href="/sessions/' + s.id + '">' + window.esc(s.name) + '</a><span class="db-sub">' + window.esc(s.rubric_name || '') + '</span></th>' +
                    '<td data-label="Evaluated"><span class="db-progress-cell"><span class="db-band-bar" aria-hidden="true"><i style="width:' + p + '%"></i></span>' +
                    s.evaluated_count + ' of ' + s.repository_count + '</span></td>' +
                    '<td data-label="Status">' + window.esc(s.status) + '</td><td data-label="Next step"><span class="next-step ' + next.tone + '">' + next.text + '</span></td></tr>';
            }).join('') + '</tbody></table>';
    }

    async function loadModelStatus() {
        var box = el('modelStatus');
        try {
            var d = await (await fetch('/api/system/model')).json();
            box.innerHTML = d.ready
                ? '<span class="db-state-mark is-ok" aria-hidden="true"></span>The AI is ready to evaluate.'
                : '<span class="db-state-mark is-risk" aria-hidden="true"></span>The AI can’t be reached, so new evaluations will fail. Ask your admin to start it.';
        } catch (_) {
            box.innerHTML = '<span class="db-state-mark is-idle" aria-hidden="true"></span>Couldn’t check whether the AI is ready.';
        }
    }

    async function loadDashboard() {
        var refresh = el('dbRefresh');
        refresh.disabled = true;
        try {
            var r = await fetch('/api/dashboard');
            var d = await r.json().catch(function() { return {}; });
            if (!r.ok) throw new Error(d.error || ('the server answered ' + r.status));
            el('dashboardError').hidden = true;
            renderSummary(d);
            renderReview(d);
            renderProgress(d);
            renderSimilarity(d);
            renderAttention(d);
            renderSessions(d);
            el('dbUpdated').textContent = 'Updated ' + new Intl.DateTimeFormat(undefined, { timeStyle: 'short' }).format(new Date());
            clearTimeout(pollTimer);
            if (Number(d.metrics.running_count || 0) > 0) pollTimer = setTimeout(loadDashboard, POLL_MS);
        } catch (e) {
            el('dashboardErrorText').textContent = 'Home couldn’t load (' + e.message + '). Your data is safe. Check that the server is running, then try again.';
            el('dashboardError').hidden = false;
            el('dbSummary').textContent = 'Nothing to show until the server answers.';
        } finally {
            refresh.disabled = false;
        }
    }

    var howClose = el('howClose');
    if (howClose) howClose.addEventListener('click', function() {
        el('howItWorks').hidden = true;
        localStorage.setItem('howItWorksHidden', '1');
    });
    el('dbRefresh').addEventListener('click', loadDashboard);
    el('dbRetry').addEventListener('click', loadDashboard);
    loadDashboard();
    loadModelStatus();
});
