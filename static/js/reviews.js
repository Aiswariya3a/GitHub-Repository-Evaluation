// Reviews: every mark waiting for an instructor, across sessions.
document.addEventListener('DOMContentLoaded', function() {
    var body = document.getElementById('reviewsBody');
    if (!body) return;
    var sessionFilter = document.getElementById('sessionFilter');
    var chips = document.getElementById('reviewFilterChips');
    var show = 'todo', sessions = [], entries = [];
    var STATUS = { pending: ['Needs review', 'status-needs-review'], in_review: ['Review started', 'status-review-started'], reviewed: ['Reviewed', 'status-reviewed'] };
    var REASON = { low_confidence: 'AI unsure', assignment_check: 'Assignment check', manual_override: 'Sent by an instructor', random_sample: 'Random spot check' };
    var esc = window.esc;

    function repoName(url) { return String(url || '').replace(/^https?:\/\/(www\.)?github\.com\//i, '').replace(/\.git$/i, ''); }

    async function load() {
        try {
            if (!sessions.length) {
                var r = await fetch('/api/sessions');
                if (!r.ok) throw new Error('Sessions could not be loaded.');
                sessions = await r.json();
                sessionFilter.innerHTML = '<option value="">All sessions</option>' + sessions.map(function(s) {
                    return '<option value="' + esc(s.id) + '">' + esc(s.name) + '</option>';
                }).join('');
            }
            var chosen = sessionFilter.value ? sessions.filter(function(s) { return s.id === sessionFilter.value; }) : sessions;
            var lists = await Promise.all(chosen.map(async function(s) {
                try {
                    var r = await fetch('/api/reviews/' + s.id);
                    var d = await r.json();
                    return r.ok ? (d.queue || []).map(function(e) { e._session = s; return e; }) : [];
                } catch (_) { return []; }
            }));
            entries = [].concat.apply([], lists);
            document.getElementById('reviewsError').hidden = true;
            render();
        } catch (err) {
            var box = document.getElementById('reviewsError');
            box.hidden = false; box.textContent = err.message + ' Refresh the page to try again.';
        }
    }

    function render() {
        var counts = { pending: 0, in_review: 0, reviewed: 0 };
        entries.forEach(function(e) { counts[e.status] = (counts[e.status] || 0) + 1; });
        var todo = counts.pending + counts.in_review;
        document.getElementById('reviewsSummary').textContent = entries.length
            ? window.plural(todo, 'mark') + ' to review' + (counts.in_review ? ' (' + counts.in_review + ' started)' : '') + ' · ' + counts.reviewed + ' reviewed'
            : 'Nothing has been sent for review yet.';
        var rows = entries.filter(function(e) {
            return show === 'todo' ? e.status !== 'reviewed' : show === 'reviewed' ? e.status === 'reviewed' : true;
        });
        // Work first, then lowest mark first: the riskiest marks get looked at soonest.
        rows.sort(function(a, b) {
            return (a.status === 'reviewed') - (b.status === 'reviewed') ||
                (a.mark == null ? 99 : Number(a.mark)) - (b.mark == null ? 99 : Number(b.mark)) ||
                String(a.roll_number).localeCompare(String(b.roll_number), undefined, { numeric: true });
        });
        if (!rows.length) {
            body.innerHTML = '<tr><td colspan="6" class="empty-table">' + (show === 'todo'
                ? (entries.length ? 'All caught up: every mark has been reviewed.' : 'Nothing to review. Marks the AI is unsure about appear here after an evaluation.')
                : 'No reviews here yet.') + '</td></tr>';
            return;
        }
        body.innerHTML = rows.map(function(e) {
            var s = e._session, st = STATUS[e.status] || STATUS.pending;
            var href = '/sessions/' + s.id + '/repositories/' + e.repository_id;
            var done = e.status === 'reviewed';
            return '<tr' + (done ? ' class="is-done"' : '') + '>' +
                '<th scope="row" data-label="Student"><a href="' + href + (done ? '' : '?tab=review') + '">' + esc(e.roll_number || '—') + '</a><span class="db-sub">' + esc(repoName(e.repo_url)) + '</span></th>' +
                '<td data-label="Session">' + esc(s.name) + '</td>' +
                '<td data-label="Mark">' + (e.mark == null ? '<span class="muted">—</span>' : '<strong>' + Number(e.mark).toFixed(1) + '</strong><span class="muted"> / 20</span>') + '</td>' +
                '<td data-label="Why it’s here">' + esc(REASON[e.flag_reason] || 'Flagged') + '</td>' +
                '<td data-label="Status"><span class="status-badge ' + st[1] + '">' + st[0] + '</span></td>' +
                '<td class="action-cell"><a class="' + (done ? 'table-btn' : 'table-btn primary') + '" href="' + href + (done ? '' : '?tab=review') + '">' + (done ? 'View' : e.status === 'in_review' ? 'Continue' : 'Review') + '<span class="sr-only"> ' + esc(e.roll_number || '') + '</span></a></td></tr>';
        }).join('');
    }

    chips.addEventListener('click', function(e) {
        var b = e.target.closest('[data-status]');
        if (!b) return;
        show = b.dataset.status;
        [].forEach.call(chips.children, function(c) { var on = c === b; c.classList.toggle('active', on); c.setAttribute('aria-pressed', String(on)); });
        render();
    });
    sessionFilter.addEventListener('change', load);
    load();
});
