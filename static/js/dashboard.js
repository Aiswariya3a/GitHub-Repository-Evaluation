if (typeof window.dateShort !== 'function') {
    window.dateShort = function(v) { return v ? new Intl.DateTimeFormat(undefined, {dateStyle:'medium'}).format(new Date(v)) : '\u2014'; };
}
if (typeof window.esc !== 'function') {
    window.esc = function(v) { return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); };
}

// --- Dashboard page (session listing) ---
document.addEventListener('DOMContentLoaded', function() {
    var sessionDialog = document.getElementById('sessionDialog');
    if (!sessionDialog) return; // Not on dashboard page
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

    function sessionNextStep(item, total, done) {
        var awaiting = Number(item.awaiting_review || 0);
        if (!total) return 'Add repositories';
        if (done < total) return (total - done) + ' to evaluate';
        if (awaiting) return awaiting + ' awaiting your review';
        return 'All scores reviewed';
    }

    function sessionCard(item) {
        var total = Number(item.repository_count || 0);
        var done = Number(item.evaluated_count || 0);
        var awaiting = Number(item.awaiting_review || 0);
        var pct = total ? Math.round(done / total * 100) : 0;
        var average = item.average_mark === null || item.average_mark === undefined ? null : Number(item.average_mark);
        return '<article class="session-card new-session-card">' +
            '<div class="card-top"><span class="status-badge ' + window.statusTone(item.status) + '">' + window.esc(item.status) + '</span>' +
            '<span class="muted">' + window.dateShort(item.created_at) + '</span>' +
            '<button type="button" class="delete-btn" data-delete-session="' + item.id + '" data-name="' + window.esc(item.name) + '" aria-label="Delete session ' + window.esc(item.name) + '">×</button></div>' +
            '<h3><a class="session-card-link" href="/sessions/' + item.id + '">' + window.esc(item.name) + '</a></h3>' +
            '<p class="session-card-rubric">' + window.esc(item.rubric_name || 'No rubric') + '</p>' +
            '<p class="session-card-next' + (awaiting ? ' is-warn' : '') + '">' + sessionNextStep(item, total, done) + '</p>' +
            '<dl class="session-card-facts"><div><dt>Evaluated</dt><dd>' + done + ' of ' + total + '</dd></div>' +
            '<div><dt>Class average</dt><dd>' + (average === null ? '—' : average.toFixed(1) + '<small>/20</small>') + '</dd></div></dl>' +
            (pct < 100 && total ? '<div class="progress-bar" aria-hidden="true"><span style="width:' + pct + '%"></span></div>' : '') +
            '<div class="card-footer"><span>Updated ' + window.dateShort(item.updated_at) + '</span></div></article>';
    }

    document.addEventListener('click', function(e) {
        var b = e.target.closest('[data-delete-session]');
        if (b) window.deleteSession(b.dataset.deleteSession, b.dataset.name);
    });

    window.deleteSession = async function(id, name) {
        if (!await window.confirmAction('Delete session "' + name + '" and all its repositories and evaluations? This cannot be undone.', 'Delete session')) return;
        var r = await fetch('/api/sessions/' + id, { method: 'DELETE' });
        if (!r.ok) { var d = await r.json(); window.toast(d.error || 'Failed to delete', 'error'); return; }
        window.toast('Session deleted');
        loadSessions();
    };

    async function loadSessions() {
        try {
            var response = await fetch('/api/sessions');
            if (!response.ok) throw new Error('Unable to load sessions.');
            var items = await response.json();
            var groups = { Active: [], Completed: [] };
            items.forEach(function(item) {
                if (item.status === 'Completed') {
                    groups.Completed.push(item);
                } else {
                    groups.Active.push(item);
                }
            });
            for (var status in groups) {
                var list = groups[status];
                var countEl = document.getElementById(status.toLowerCase() + 'Count');
                var sessionsEl = document.getElementById(status.toLowerCase() + 'Sessions');
                if (countEl) countEl.textContent = list.length;
                if (sessionsEl) {
                    sessionsEl.innerHTML = list.length
                        ? list.map(sessionCard).join('')
                        : '<div class="empty-card">No ' + status.toLowerCase() + ' sessions</div>';
                }
            }
            var repos = items.reduce(function(n, x) { return n + Number(x.repository_count || 0); }, 0);
            var awaiting = items.reduce(function(n, x) { return n + Number(x.awaiting_review || 0); }, 0);
            var statsEl = document.getElementById('dashboardStats');
            if (statsEl) {
                statsEl.innerHTML = items.length
                    ? groups.Active.length + ' active · ' + groups.Completed.length + ' completed · ' + repos + ' repositories' +
                      (awaiting ? ' · <a href="/reviews">' + awaiting + ' awaiting your review</a>' : '')
                    : 'No sessions yet. Create one to start evaluating an assignment.';
            }
        } catch (error) {
            var box = document.getElementById('dashboardError');
            if (box) { box.hidden = false; box.textContent = error.message; }
        }
    }

    async function loadRubrics() {
        var items = await fetch('/api/rubrics').then(function(r) { return r.json(); });
        if (sessionRubric) {
            sessionRubric.innerHTML = items.map(function(x) {
                return '<option value="' + x.version_id + '" ' + (x.is_default ? 'selected' : '') + '>' +
                    window.esc(x.name) + ' \u00B7 v' + x.version + (x.rubric_type === 'System' ? ' (System)' : '') + '</option>';
            }).join('');
        }
    }

    window.duplicateSelectedRubric = async function() {
        if (!sessionRubric) return;
        var selected = sessionRubric.options[sessionRubric.selectedIndex];
        var r = await fetch('/api/rubrics/versions/' + sessionRubric.value + '/duplicate', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: selected.text.split(' \u00B7 ')[0] + ' Copy' })
        });
        var d = await r.json();
        if (!r.ok) { window.toast(d.error, 'error'); return; }
        await loadRubrics();
        sessionRubric.value = d.version_id;
        window.toast('Editable rubric copy created');
    };

    var sessionForm = document.getElementById('sessionForm');
    if (sessionForm) {
        sessionForm.addEventListener('submit', async function(event) {
            event.preventDefault();
            var button = event.submitter;
            button.disabled = true;
            var response = await fetch('/api/sessions', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name: sessionName ? sessionName.value : '', description: sessionDescription ? sessionDescription.value : '', rubric_version_id: sessionRubric ? sessionRubric.value : '',
                    settings: newSetup ? newSetup.read() : null })
            });
            var data = await response.json();
            button.disabled = false;
            if (!response.ok) { if (formError) formError.textContent = data.error || 'Unable to create session.'; return; }
            location.href = '/sessions/' + data.id;
        });
    }

    loadSessions();
    loadRubrics();
    // "New session" links elsewhere point here with ?new=1: open the dialog straight away.
    var params = new URLSearchParams(location.search);
    if (params.has('new')) {
        history.replaceState(null, '', location.pathname + location.hash);
        window.openSessionDialog();
    }
});

// --- Overview page: the instructor's to-do list ---
document.addEventListener('DOMContentLoaded', function() {
    var reviewList = document.getElementById('reviewList');
    if (!reviewList) return; // Not on the overview page

    var POLL_MS = 15000;
    var pollTimer = null;
    var BANDS = [
        { key: 'strong', label: 'Strong', range: '16 – 20', tone: 'is-strong' },
        { key: 'track', label: 'On track', range: '12 – 15.9', tone: 'is-track' },
        { key: 'review', label: 'Borderline', range: '8 – 11.9', tone: 'is-borderline' },
        { key: 'low', label: 'At risk', range: 'below 8', tone: 'is-risk' },
        { key: 'unscored', label: 'No AI score', range: 'imported', tone: 'is-none' }
    ];

    function el(id) { return document.getElementById(id); }
    function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }
    function repoName(url) {
        var parts = String(url || '').replace(/\.git$/, '').split('/').filter(Boolean);
        return parts.length >= 4 ? parts.slice(-2).join('/') : String(url || '');
    }
    function score(v) { return v == null ? null : Number(v).toFixed(1); }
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
    function reviewChip(status) {
        if (status === 'in_review') return chip('In review', 'is-warn');
        if (status === 'pending') return chip('Awaiting review', 'is-warn');
        if (status === 'reviewed') return chip('Reviewed', 'is-ok');
        return '';
    }
    // Rubric criterion names are sometimes stored as keys ("coding_standards").
    function criterionLabel(name) {
        var text = String(name || '').replace(/_/g, ' ').trim();
        return text ? text.charAt(0).toUpperCase() + text.slice(1).toLowerCase() : 'a criterion';
    }
    // The criterion to look at first: one the AI could not assess, else its least confident one.
    function weakestChip(x) {
        if (x.rubric_mismatch) return chip('Scored with another rubric', 'is-risk');
        if (x.weakest_not_evaluated) return chip('Not evaluated: ' + criterionLabel(x.weakest_name), 'is-risk');
        var p = pct(x.weakest_confidence);
        if (p == null) return '';
        return chip('Least sure: ' + criterionLabel(x.weakest_name) + ' · ' + p + '%', p < 60 ? 'is-risk' : p < 80 ? 'is-warn' : 'is-quiet');
    }
    function scoreText(v) {
        var s = score(v);
        return s == null ? '<span class="db-score is-none">No AI score</span>'
                         : '<span class="db-score"><strong>' + s + '</strong> / 20</span>';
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
        if (!m.session_count) parts.push('Create a session to start evaluating student repositories.');
        else if (waiting) parts.push(plural(waiting, 'AI score') + (waiting === 1 ? ' is' : ' are') + ' waiting for your review.');
        else parts.push('Nothing is waiting for your review.');
        if (running) parts.push(plural(running, 'evaluation') + (running === 1 ? ' is' : ' are') + ' running.');
        if (d.similarity_total) parts.push(plural(d.similarity_total, 'pair') + ' of submissions look similar.');
        el('dbSummary').textContent = parts.join(' ');
    }

    function renderReview(d) {
        var items = d.review_queue || [];
        el('reviewCount').textContent = d.review_total;
        reviewList.removeAttribute('aria-busy');
        el('reviewFoot').hidden = !items.length;
        if (!items.length) {
            reviewList.innerHTML = empty('No AI scores need a second look. Evaluations the model is unsure about appear here automatically.');
            return;
        }
        el('reviewNext').href = reviewHref(items[0]);
        reviewList.innerHTML = items.map(function(x) {
            var unsure = Number(x.low_confidence_count || 0);
            var meta = window.esc(repoName(x.repo_url)) + ' · ' + window.esc(x.session_name) +
                (unsure ? ' · ' + plural(unsure, 'uncertain criterion', 'uncertain criteria') : '');
            return row(reviewHref(x), window.esc(x.roll_number), meta,
                scoreText(x.normalized_to_20) + weakestChip(x) + reviewChip(x.review_status));
        }).join('');
        if (d.review_total > items.length) {
            reviewList.innerHTML += '<li class="db-more">' + plural(d.review_total - items.length, 'more score') + ' in the review queue</li>';
        }
    }

    function renderProgress(d) {
        var m = d.metrics;
        var total = Number(m.repository_count || 0), done = Number(m.evaluated_count || 0);
        var running = Number(m.running_count || 0), failed = Number(m.failed_count || 0);
        var notYet = Math.max(0, total - done - running - failed);
        var scored = Number(m.scored_count || 0);
        var facts = [
            ['Evaluated', done + ' of ' + total],
            ['Not yet evaluated', notYet],
            ['Running now', running],
            ['Failed', failed],
            ['Class average', scored ? Number(m.average_health).toFixed(1) + ' / 20 <span class="db-fact-note">from ' + plural(scored, 'AI score') + '</span>' : '—']
        ];
        el('progressFacts').innerHTML = facts.map(function(f) {
            var warn = f[0] === 'Failed' && f[1] > 0 ? ' class="is-risk"' : '';
            return '<div><dt>' + f[0] + '</dt><dd' + warn + '>' + f[1] + '</dd></div>';
        }).join('');

        var dist = d.score_distribution || {};
        var bandTotal = BANDS.reduce(function(n, b) { return n + Number(dist[b.key] || 0); }, 0);
        el('scoreBands').innerHTML = BANDS.filter(function(b) { return b.key !== 'unscored' || dist.unscored; }).map(function(b) {
            var n = Number(dist[b.key] || 0);
            var w = bandTotal ? n / bandTotal * 100 : 0;
            return '<li class="' + b.tone + '"><span class="db-band-label">' + b.label + ' <span>' + b.range + '</span></span>' +
                '<span class="db-band-bar" aria-hidden="true"><i style="width:' + w + '%"></i></span><strong>' + n + '</strong></li>';
        }).join('');
    }

    function renderSimilarity(d) {
        var items = d.similarity_alerts || [];
        var threshold = Math.round(Number(d.similarity_threshold || 0.8) * 100);
        el('similarityCount').textContent = d.similarity_total;
        el('similarityNote').textContent = 'Pairs of repositories in the same session that are at least ' + threshold + '% similar.';
        el('similarityList').innerHTML = items.length ? items.map(function(x) {
            return row('/sessions/' + x.session_id, window.esc(x.roll1) + ' and ' + window.esc(x.roll2),
                window.esc(x.session_name), chip(pct(x.similarity) + '% similar', 'is-risk'));
        }).join('') : empty('No pairs at or above ' + threshold + '% similarity. Run the similarity check from a session to compare its submissions.', '/sessions', 'Go to sessions');
    }

    function attentionTrail(x) {
        if (x.evaluation_status === 'Failed') return chip('Evaluation failed', 'is-risk');
        if (x.evaluation_status === 'Evaluating') return chip('Running · ' + Number(x.progress_pct || 0) + '%', 'is-info');
        if (x.rubric_mismatch) return chip('Scored with another rubric', 'is-risk');
        var n = Number(x.unevaluated_count || 0);
        return scoreText(x.normalized_to_20) + chip(plural(n, 'criterion', 'criteria') + ' not evaluated', 'is-warn');
    }

    function renderAttention(d) {
        var items = d.attention || [];
        el('attentionCount').textContent = d.attention_total;
        el('attentionList').innerHTML = items.length ? items.map(function(x) {
            var meta = window.esc(repoName(x.repo_url)) + ' · ' + window.esc(x.session_name) + ' · ' + ago(x.updated_at);
            var href = x.evaluation_status === 'Completed' ? reviewHref(x) : repoHref(x);
            return row(href, window.esc(x.roll_number), meta, attentionTrail(x));
        }).join('') : empty('Nothing else needs attention: no failed or running evaluations, and every score covers its whole rubric.');
        if (d.attention_total > items.length) {
            el('attentionList').innerHTML += '<li class="db-more">' + plural(d.attention_total - items.length, 'more repository', 'more repositories') + '</li>';
        }
    }

    function sessionNext(s) {
        if (!s.repository_count) return 'Add repositories';
        if (s.running_count) return plural(s.running_count, 'evaluation') + ' running';
        if (s.evaluated_count < s.repository_count) return plural(s.repository_count - s.evaluated_count, 'repository', 'repositories') + ' to evaluate';
        if (s.awaiting_review) return plural(s.awaiting_review, 'score') + ' to review';
        return s.status === 'Completed' ? 'Finalized' : 'Ready to finalize';
    }

    function renderSessions(d) {
        var items = d.sessions || [];
        if (!items.length) {
            el('recentSessions').innerHTML = '<ul class="db-list">' + empty('No sessions yet. A session groups one assignment’s repositories under a rubric.', '/sessions?new=1', 'Create a session') + '</ul>';
            return;
        }
        el('recentSessions').innerHTML = '<table class="db-table"><thead><tr><th scope="col">Session</th><th scope="col">Rubric</th>' +
            '<th scope="col">Evaluated</th><th scope="col">Status</th><th scope="col">Next step</th></tr></thead><tbody>' +
            items.map(function(s) {
                var p = s.repository_count ? Math.round(s.evaluated_count / s.repository_count * 100) : 0;
                return '<tr><th scope="row"><a href="/sessions/' + s.id + '">' + window.esc(s.name) + '</a></th>' +
                    '<td>' + window.esc(s.rubric_name || '—') + '</td>' +
                    '<td><span class="db-progress-cell"><span class="db-band-bar" aria-hidden="true"><i style="width:' + p + '%"></i></span>' +
                    s.evaluated_count + ' of ' + s.repository_count + '</span></td>' +
                    '<td>' + window.esc(s.status) + '</td><td>' + sessionNext(s) + '</td></tr>';
            }).join('') + '</tbody></table>';
    }

    async function loadModelStatus() {
        var box = el('modelStatus');
        try {
            var r = await fetch('/api/system/model');
            var d = await r.json();
            box.innerHTML = d.ready
                ? '<span class="db-state-mark is-ok" aria-hidden="true"></span>Evaluation model ready: ' + window.esc(d.models.join(', '))
                : '<span class="db-state-mark is-risk" aria-hidden="true"></span>Evaluation model unavailable. New evaluations will fail until it is running. <span class="db-fact-note">' + window.esc(d.message) + '</span>';
        } catch (_) {
            box.innerHTML = '<span class="db-state-mark is-idle" aria-hidden="true"></span>Could not check the evaluation model.';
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
            el('dashboardErrorText').textContent = 'The dashboard could not load (' + e.message + '). Your data is safe; check that the server is running, then try again.';
            el('dashboardError').hidden = false;
            el('dbSummary').textContent = 'Dashboard data is unavailable.';
        } finally {
            refresh.disabled = false;
        }
    }

    el('dbRefresh').addEventListener('click', loadDashboard);
    el('dbRetry').addEventListener('click', loadDashboard);
    loadDashboard();
    loadModelStatus();
});

// --- Analytics page ---
document.addEventListener('DOMContentLoaded', function() {
    var analyticsStats = document.getElementById('analyticsStats');
    if (!analyticsStats) return; // Not on analytics page

    Promise.all([
        fetch('/api/dashboard').then(function(r) { return r.json(); }),
        fetch('/api/sessions').then(function(r) { return r.json(); })
    ]).then(function(results) {
        // Clear error on success
        var errEl = document.getElementById('analyticsError');
        if (errEl) errEl.hidden = true;
        var d = results[0], s = results[1];
        var m = d.metrics;

        // KPI stats
        analyticsStats.innerHTML =
            '<article class="metric-card"><p class="metric-label">Analyzed</p><p class="metric-value">' + m.evaluated_count + '</p></article>' +
            '<article class="metric-card"><p class="metric-label">Average health</p><p class="metric-value">' + Number(m.average_health || 0).toFixed(1) + '/20</p></article>' +
            '<article class="metric-card"><p class="metric-label">Running</p><p class="metric-value">' + m.running_count + '</p></article>';

        // Score distribution
        var dist = d.score_distribution || {};
        var distContainer = document.getElementById('scoreDistribution');
        if (distContainer) {
            var distTotal = Object.values(dist).reduce(function(a, b) { return a + Number(b); }, 0) || 1;
            distContainer.innerHTML = [
                { label: 'Strong (16 – 20)', key: 'strong', color: 'var(--emerald)' },
                { label: 'On track (12 – 15.9)', key: 'track', color: 'var(--indigo-text)' },
                { label: 'Borderline (8 – 11.9)', key: 'review', color: 'var(--amber)' },
                { label: 'At risk (below 8)', key: 'low', color: 'var(--red)' },
                { label: 'No AI score (imported)', key: 'unscored', color: 'var(--muted)' }
            ].map(function(item) {
                var count = Number(dist[item.key] || 0);
                var pct = count / distTotal * 100;
                return '<div><span>' + item.label + '</span><div class="distribution-bar"><i style="width:' + pct + '%;background:' + item.color + '"></i></div><strong>' + count + '</strong></div>';
            }).join('');
        }

        // Session comparison
        var compContainer = document.getElementById('sessionComparison');
        if (compContainer && s.length) {
            compContainer.innerHTML = '<table><thead><tr><th>Session</th><th>Status</th><th>Evaluated</th><th>Total</th><th>Completion</th></tr></thead><tbody>' +
                s.map(function(x) {
                    var pct = x.repository_count ? Math.round(x.evaluated_count / x.repository_count * 100) : 0;
                    return '<tr><td><strong>' + window.esc(x.name) + '</strong></td>' +
                        '<td><span class="status-badge session-' + x.status.toLowerCase() + '">' + window.esc(x.status) + '</span></td>' +
                        '<td>' + x.evaluated_count + '</td><td>' + x.repository_count + '</td>' +
                        '<td><div class="progress-bar"><span style="width:' + pct + '%"></span></div><span class="muted">' + pct + '%</span></td></tr>';
                }).join('') + '</tbody></table>';
        }

        // Session completion bars (existing functionality)
        var completionEl = document.getElementById('completionAnalytics');
        if (completionEl) {
            completionEl.innerHTML = s.map(function(x) {
                var pct = x.repository_count ? Math.round(x.evaluated_count / x.repository_count * 100) : 0;
                return '<div><span>' + window.esc(x.name) + '</span><div class="distribution-bar"><i style="width:' + pct + '%"></i></div><strong>' + pct + '%</strong></div>';
            }).join('') || '<p class="empty-state">No sessions available.</p>';
        }
    }).catch(function(err) {
        var errEl = document.getElementById('analyticsError');
        if (errEl) { errEl.hidden = false; errEl.textContent = 'Failed to load analytics: ' + err.message; }
    });
});
