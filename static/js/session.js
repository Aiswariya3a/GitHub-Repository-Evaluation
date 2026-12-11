document.addEventListener('DOMContentLoaded', function() {
    var page = document.getElementById('sessionPage');
    if (!page) return;
    var sid = page.dataset.sessionId;
    var data = null, lastPayload = '', filter = 'all', query = '', sort = 'roll', pageNum = 1;
    var PAGE_SIZE = 12;
    var selected = new Set(), visible = [];
    var el = function(id) { return document.getElementById(id); };
    var esc = window.esc;

    var plural = window.plural;
    function repoName(url) { return String(url || '').replace(/^https?:\/\/(www\.)?github\.com\//i, '').replace(/\.git$/i, '').replace(/\/$/, ''); }
    function repoHref(r) { return '/sessions/' + sid + '/repositories/' + r.id; }
    function hasMark(r) { return r.normalized !== null && r.normalized !== undefined; }

    // One status per repository. What the instructor must act on comes first, then the mark band.
    function cardStatus(r) {
        if (r.status === 'Evaluating') return 'Evaluating';
        if (r.status === 'Failed') return 'Failed';
        if (r.status === 'Pending') return 'Not evaluated';
        if (r.rubric_mismatch) return 'Needs re-evaluation';
        if (r.review_status === 'in_review') return 'Review started';
        if (r.needs_review) return 'Needs review';
        if (r.has_review) return 'Reviewed';
        return r.display_status || 'No AI score';
    }

    function card(r) {
        var running = r.status === 'Evaluating', done = r.status === 'Completed';
        var status = cardStatus(r), roll = esc(r.roll_number);
        var notes = [];
        if (r.error && r.status === 'Failed') notes.push('<p class="card-note is-risk">' + esc(r.error) + '</p>');
        if (done && !r.rubric_mismatch && r.unevaluated_count) notes.push('<p class="card-note is-warn">' + plural(r.unevaluated_count, 'criterion', 'criteria') + ' not scored by the AI</p>');
        (r.assignment_checks || []).filter(function(c) { return c.level === 'review'; }).slice(0, 2).forEach(function(c) {
            notes.push('<p class="card-note is-warn">' + esc(c.title) + '</p>');
        });
        if (r.needs_review && r.low_confidence_count) notes.push('<p class="card-note">AI unsure about ' + plural(r.low_confidence_count, 'criterion', 'criteria') + '</p>');
        var mark = hasMark(r)
            ? Number(r.normalized).toFixed(1) + '<small>/20</small>'
            : '<span class="muted" title="' + (done ? 'Imported without an AI score' : 'Not evaluated yet') + '">—</span>';
        var actions = '<a role="menuitem" href="' + repoHref(r) + '">Open</a>' +
            (r.needs_review ? '<a role="menuitem" href="' + repoHref(r) + '?tab=review">Review marks</a>' : '') +
            (done ? (hasMark(r) ? '<a role="menuitem" href="' + repoHref(r) + '/report">Download PDF report</a>' : '') + '<button type="button" role="menuitem" data-action="reevaluate" data-id="' + r.id + '">Evaluate again</button>'
                  : running ? '' : '<button type="button" role="menuitem" data-action="evaluate" data-id="' + r.id + '">Evaluate now</button>') +
            '<button type="button" role="menuitem" class="danger-text" data-action="delete" data-id="' + r.id + '">Delete…</button>';
        return '<article class="repository-card' + (selected.has(r.id) ? ' selected' : '') + '">' +
            '<div class="repository-card-top">' +
            '<label class="check" title="Select to evaluate several at once"><input type="checkbox" data-select="' + r.id + '" aria-label="Select ' + roll + '"' + (selected.has(r.id) ? ' checked' : '') + '><span aria-hidden="true"></span></label>' +
            '<span class="status-badge ' + window.statusTone(status) + '">' + esc(status) + '</span>' +
            '<div class="context-menu"><button type="button" aria-haspopup="menu" aria-expanded="false" aria-label="Actions for ' + roll + '">' + window.dotsIcon + '</button><div role="menu">' + actions + '</div></div></div>' +
            '<a class="repository-card-title" href="' + repoHref(r) + (r.needs_review ? '?tab=review' : '') + '"><strong>' + roll + '</strong><small>' + esc(repoName(r.repo_url)) + '</small></a>' +
            '<div class="repository-metrics">' +
            '<div><span>AI mark</span><strong>' + mark + '</strong></div>' +
            '<div><span>Commits</span><strong>' + (r.commit_count || 0) + '</strong></div>' +
            '<div><span>Evaluated</span><strong class="date-value">' + (r.evaluated_at ? window.dateShort(r.evaluated_at) : '—') + '</strong></div></div>' +
            (running ? '<div class="progress-label">' + esc(r.current_step || 'Evaluating') + ' · ' + (Number(r.progress_pct) || 0) + '%</div>' +
                '<div class="progress-bar"><span style="width:' + (Number(r.progress_pct) || 0) + '%"></span></div>' : '') +
            notes.join('') + '</article>';
    }

    var FILTERS = {
        all: function() { return true; },
        review: function(r) { return r.needs_review || r.rubric_mismatch; },
        todo: function(r) { return r.status === 'Pending' || r.status === 'Failed'; },
        running: function(r) { return r.status === 'Evaluating'; },
        done: function(r) { return r.status === 'Completed'; }
    };
    function markOf(r, missing) { return hasMark(r) ? Number(r.normalized) : missing; }

    function renderRepositories() {
        var rows = (data && data.repositories || []).filter(function(r) {
            return FILTERS[filter](r) && (r.roll_number + ' ' + r.repo_url).toLowerCase().includes(query);
        });
        rows.sort(function(a, b) {
            if (sort === 'low') return markOf(a, Infinity) - markOf(b, Infinity);
            if (sort === 'high') return markOf(b, -Infinity) - markOf(a, -Infinity);
            if (sort === 'recent') return new Date(b.updated_at) - new Date(a.updated_at);
            return String(a.roll_number).localeCompare(String(b.roll_number), undefined, { numeric: true });
        });
        var pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
        pageNum = Math.min(pageNum, pages);
        visible = rows.slice((pageNum - 1) * PAGE_SIZE, pageNum * PAGE_SIZE);
        el('selectAll').checked = visible.length > 0 && visible.every(function(r) { return selected.has(r.id); });
        el('repositoryGrid').innerHTML = visible.map(card).join('') ||
            '<div class="polished-empty wide"><strong>' + (data && data.repositories.length ? 'No repositories match' : 'No repositories yet') + '</strong><p>' +
            (data && data.repositories.length ? 'Clear the search or choose another filter.' : 'Add each student’s GitHub link, one at a time or from an Excel sheet.') + '</p></div>';
        el('repositoryCount').textContent = rows.length;
        el('pageLabel').textContent = 'Page ' + pageNum + ' of ' + pages;
        el('previousPage').disabled = pageNum === 1;
        el('nextPage').disabled = pageNum === pages;
        el('selectedCount').textContent = selected.size;
        el('bulkBar').hidden = !selected.size;
        document.querySelector('.pagination').hidden = pages === 1;
    }

    function setFilter(name) {
        filter = name; pageNum = 1;
        [...el('filterChips').children].forEach(function(x) {
            var on = x.dataset.filter === name;
            x.classList.toggle('active', on); x.setAttribute('aria-pressed', String(on));
        });
        renderRepositories();
    }

    function renderPlagiarism(plagiarism) {
        var container = el('plagiarismContent');
        el('plagiarismSection').hidden = !(plagiarism && plagiarism.length);
        if (!plagiarism || !plagiarism.length) return;
        container.innerHTML = '<table class="data-table"><thead><tr><th scope="col">Student</th><th scope="col">Similar to</th><th scope="col">How alike</th></tr></thead><tbody>' +
            plagiarism.map(function(p) {
                var high = Number(p.similarity) >= 0.8;
                return '<tr><td>' + esc(p.roll1) + '</td><td>' + esc(p.roll2) + '</td><td><span class="' + (high ? 'status-badge status-at-risk' : '') + '">' + (Number(p.similarity) * 100).toFixed(1) + '%</span></td></tr>';
            }).join('') + '</tbody></table>';
    }

    function render(d) {
        data = d;
        var s = d.session, x = d.summary;
        el('crumbName').textContent = s.name;
        el('sessionName').textContent = s.name;
        el('sessionDescription').textContent = s.description || '';
        el('sessionDescription').hidden = !s.description;
        el('sessionStatus').textContent = s.status;
        el('sessionStatus').className = 'status-badge ' + window.statusTone(s.status);
        el('sessionRubric').innerHTML = s.rubric_version_id
            ? 'Rubric: <a href="/rubrics/' + s.rubric_version_id + '">' + esc(s.rubric_name || 'Unnamed rubric') + (s.rubric_version ? ' · v' + esc(s.rubric_version) : '') + '</a> · marks out of 20'
            : 'No rubric is attached to this session.';
        el('sessionDates').textContent = 'Created ' + window.date(s.created_at) + ' · Updated ' + window.date(s.updated_at);
        renderSetup(s);
        el('sessionReport').href = '/sessions/' + sid + '/report';
        el('sessionMarks').href = '/sessions/' + sid + '/marks.xlsx';
        el('changeStatusButton').textContent = s.status === 'Active' ? 'Mark session as completed' : 'Reopen session';

        var repos = d.repositories || [];
        var isFinal = function(r) {
            return r.status === 'Completed' && hasMark(r) && !r.rubric_mismatch && !r.needs_review && !(r.unevaluated_count && !r.has_review);
        };
        var finalCount = repos.filter(isFinal).length;
        var running = repos.filter(FILTERS.running).length;
        var todo = repos.filter(FILTERS.todo).length;
        var waiting = repos.filter(FILTERS.review);
        var facts = [
            ['Students', x.total],
            ['Marked by the AI', x.scored],
            ['To review', waiting.length, waiting.length ? 'is-warn' : ''],
            ['Marks final', finalCount + '<small> of ' + x.total + '</small>'],
            ['Class average', x.average === null ? '—' : x.average.toFixed(1) + '<small>/20</small>']
        ];
        if (todo) facts.splice(2, 0, ['Not evaluated', todo, x.failed ? 'is-risk' : '']);
        el('sessionStats').innerHTML = '<dl class="summary-facts">' + facts.map(function(f) {
            return '<div><dt>' + f[0] + '</dt><dd class="' + (f[2] || '') + '">' + f[1] + '</dd></div>';
        }).join('') + '</dl>';

        var next = window.sessionNextStep({ repository_count: x.total, evaluated_count: x.completed, running_count: running, awaiting_review: waiting.length });
        if (x.total && x.completed === x.total && !waiting.length && !running) next = { text: finalCount === x.total ? 'All marks final' : 'Check the notes on each repository', tone: finalCount === x.total ? 'is-ok' : 'is-warn' };
        el('overallProgressLabel').textContent = x.total ? next.text : '';
        el('overallProgressLabel').className = 'next-step ' + next.tone;
        var evalPct = x.total ? x.completed / x.total * 100 : 0, finalPct = x.total ? finalCount / x.total * 100 : 0;
        el('finalProgressBar').style.width = finalPct + '%';
        el('overallProgressBar').style.width = Math.max(0, evalPct - finalPct) + '%';
        el('progressBarLabel').setAttribute('aria-label', x.completed + ' of ' + x.total + ' evaluated, ' + finalCount + ' final');
        el('progressSubtext').textContent = x.total
            ? x.completed + ' of ' + x.total + ' evaluated · ' + finalCount + ' of ' + x.total + ' final'
            : 'Add repositories to start';
        var evaluatedAll = x.total > 0 && x.completed === x.total;
        var steps = [['Repositories added', x.total > 0],
            ['Evaluated by the AI: ' + x.completed + ' of ' + x.total, evaluatedAll],
            [waiting.length ? 'Reviewed: ' + plural(waiting.length, 'mark') + ' left' : (x.queued ? 'All reviews done' : 'No reviews needed'), evaluatedAll && !waiting.length],
            ['Marks final: ' + finalCount + ' of ' + x.total, x.total > 0 && finalCount === x.total]];
        el('progressSteps').innerHTML = steps.map(function(v, i) {
            return '<li class="' + (v[1] ? 'done' : '') + '"><i aria-hidden="true">' + (v[1] ? window.checkIcon : i + 1) + '</i>' + esc(v[0]) + (v[1] ? '<span class="sr-only"> (done)</span>' : '') + '</li>';
        }).join('');

        // The one thing to do next is the main button.
        var primary = el('primaryAction');
        primary.hidden = false; primary.disabled = false; primary.onclick = null;
        el('addRepositoryButton').hidden = !x.total;
        if (!x.total) { primary.textContent = 'Add repositories'; primary.onclick = function() { el('addRepositoryButton').click(); }; }
        else if (todo && !running) { primary.textContent = 'Evaluate ' + plural(todo, 'repository', 'repositories'); primary.onclick = evaluatePending; }
        else if (running) { primary.textContent = plural(running, 'evaluation') + ' running…'; primary.disabled = true; }
        else if (waiting.length) { primary.textContent = 'Review ' + plural(waiting.length, 'mark'); primary.onclick = function() { location.href = repoHref(waiting[0]) + (waiting[0].rubric_mismatch ? '' : '?tab=review'); }; }
        else { primary.textContent = 'Download marks'; primary.onclick = function() { location.href = '/sessions/' + sid + '/marks.xlsx'; }; }

        renderRepositories();
        renderPlagiarism(d.plagiarism);
    }

    // Leave the page alone while the instructor is using a menu or typing, so a refresh never closes it.
    function busy() {
        return !!document.querySelector('#sessionPage .context-menu > div.open, [data-menu][aria-expanded="true"]') ||
            (document.activeElement && document.activeElement.closest && !!document.activeElement.closest('#repositoryGrid'));
    }

    async function load(force) {
        try {
            var r = await fetch('/api/sessions/' + sid);
            var text = await r.text();
            var d = JSON.parse(text);
            if (!r.ok) throw new Error(d.error || 'This session could not be loaded.');
            el('sessionError').hidden = true;
            if (!force && text === lastPayload) return;
            if (!force && busy()) return;
            lastPayload = text;
            render(d);
        } catch (e) {
            el('sessionError').hidden = false;
            el('sessionError').textContent = (e.message || 'This session could not be loaded.') + ' Retrying automatically.';
        }
    }

    function startEvaluation(repo, again) {
        repo.status = 'Evaluating'; repo.display_status = 'Evaluating'; repo.progress_pct = 0;
        return fetch('/api/sessions/' + sid + '/repositories/' + repo.id + '/' + (again ? 'reevaluate' : 'evaluate'), { method: 'POST' })
            .then(function(r) { if (!r.ok) return r.json().then(function(d) { window.toast(esc(d.error || 'Evaluation could not start for ' + repo.roll_number), 'error'); }); })
            .catch(function() { window.toast('Evaluation could not start for ' + esc(repo.roll_number) + '. Check the server is running.', 'error'); });
    }
    function find(id) { return (data && data.repositories || []).find(function(x) { return x.id === id; }); }

    async function evaluateOne(id, again) {
        var repo = find(id);
        if (!repo) return;
        if (again && !await window.confirmAction('The AI marks it again and its current scores are replaced' + (repo.has_review ? ', including the scores you reviewed' : '') + '.', 'Evaluate ' + repo.roll_number + ' again?')) return;
        startEvaluation(repo, again);
        window.toast('Evaluation started for ' + esc(repo.roll_number));
        renderRepositories();
    }

    async function bulkEvaluate() {
        if (!selected.size) return;
        var repos = [...selected].map(find).filter(Boolean);
        var again = repos.filter(function(r) { return r.status === 'Completed'; }).length;
        if (!await window.confirmAction('Evaluate ' + plural(repos.length, 'repository', 'repositories') + '?' + (again ? ' ' + again + ' already evaluated will have their AI scores replaced.' : ''), 'Evaluate selected')) return;
        repos.forEach(function(r) { startEvaluation(r, r.status === 'Completed'); });
        window.toast('Started ' + plural(repos.length, 'evaluation'));
        selected.clear();
        renderRepositories();
    }

    async function evaluatePending() {
        closeMenus();
        var pending = (data && data.repositories || []).filter(FILTERS.todo);
        if (!pending.length) { window.toast('Every repository has been evaluated.'); return; }
        if (!await window.confirmAction('The AI marks each one; this takes a few minutes per repository and you can leave this page.', 'Evaluate ' + plural(pending.length, 'repository', 'repositories') + '?')) return;
        pending.forEach(function(r) { startEvaluation(r, false); });
        window.toast('Started ' + plural(pending.length, 'evaluation'));
        renderRepositories();
    }

    async function changeSessionStatus() {
        closeMenus();
        var next = data.session.status === 'Active' ? 'Completed' : 'Active';
        if (!await window.confirmAction(next === 'Completed' ? 'It moves to Completed sessions. You can reopen it any time.' : 'It moves back to Active sessions.', next === 'Completed' ? 'Mark this session as completed?' : 'Reopen this session?')) return;
        var r = await fetch('/api/sessions/' + sid, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: next }) });
        if (!r.ok) { window.toast('The status could not be changed. Try again.', 'error'); return; }
        window.toast('Session marked ' + next.toLowerCase());
        load(true);
    }

    async function deleteRepository(id) {
        var repo = find(id);
        if (!await window.confirmAction('Its marks and reviews are deleted too. This can’t be undone.', 'Delete ' + (repo ? repo.roll_number : 'this repository') + '?')) return;
        var r = await fetch('/api/sessions/' + sid + '/repositories/' + id, { method: 'DELETE' });
        if (!r.ok) { var d = await r.json().catch(function() { return {}; }); window.toast(esc(d.error || 'The repository could not be deleted.'), 'error'); return; }
        selected.delete(id);
        window.toast('Repository deleted');
        load(true);
    }

    function closeMenus(except) {
        document.querySelectorAll('#sessionPage .context-menu > div.open').forEach(function(m) {
            if (m === except) return;
            m.classList.remove('open');
            var b = m.previousElementSibling; if (b) b.setAttribute('aria-expanded', 'false');
        });
    }
    function toggleMenu(button) {
        var menu = button.nextElementSibling, open = !menu.classList.contains('open');
        closeMenus(menu);
        menu.classList.toggle('open', open);
        button.setAttribute('aria-expanded', String(open));
        if (open) { var first = menu.querySelector('a,button'); if (first) first.focus(); }
    }

    // --- Events ---
    el('repositoryGrid').addEventListener('click', function(e) {
        var menuButton = e.target.closest('.context-menu > button');
        if (menuButton) { toggleMenu(menuButton); return; }
        var action = e.target.closest('[data-action]');
        if (!action) return;
        closeMenus();
        var id = action.dataset.id;
        if (action.dataset.action === 'evaluate') evaluateOne(id, false);
        else if (action.dataset.action === 'reevaluate') evaluateOne(id, true);
        else if (action.dataset.action === 'delete') deleteRepository(id);
    });
    el('repositoryGrid').addEventListener('change', function(e) {
        var id = e.target.dataset && e.target.dataset.select;
        if (!id) return;
        if (e.target.checked) selected.add(id); else selected.delete(id);
        e.target.closest('.repository-card').classList.toggle('selected', e.target.checked);
        el('selectedCount').textContent = selected.size;
        el('bulkBar').hidden = !selected.size;
    });
    el('quickActionsButton').innerHTML = window.dotsIcon;
    document.addEventListener('click', function(e) { if (!e.target.closest('.context-menu')) closeMenus(); });
    document.addEventListener('keydown', function(e) {
        if (e.key !== 'Escape') return;
        var open = document.querySelector('#sessionPage .context-menu > div.open');
        if (open) { closeMenus(); open.previousElementSibling.focus(); }
    });
    el('evaluatePendingButton').addEventListener('click', evaluatePending);
    el('changeStatusButton').addEventListener('click', changeSessionStatus);

    // ── Assignment setup: what the evaluator should assume about this assignment ──
    function renderSetup(s) {
        var box = el('sessionSetup');
        var settings = s.settings || {};
        el('setupBanner').innerHTML = '';
        if (!(s.setup || []).length) {
            box.innerHTML = '';
            el('setupBanner').innerHTML = '<div class="grading-banner is-warn setup-missing"><div><strong>Tell the AI about this assignment</strong>' +
                '<p>Without the assignment setup, it guesses whether this was individual or team work and whether AI tools were allowed.</p></div>' +
                '<button type="button" class="secondary-btn" data-edit-setup>Add setup</button></div>';
            return;
        }
        var chips = s.setup.map(function(t) { return '<li>' + esc(t) + '</li>'; });
        if (settings.deadline) chips.splice(3, 0, '<li>Deadline ' + esc(window.date(settings.deadline)) + '</li>');
        box.innerHTML = '<ul class="setup-chips" aria-label="Assignment setup">' + chips.join('') + '</ul>' +
            '<button type="button" class="link-button" data-edit-setup>Edit setup</button>';
    }
    var editSetup = window.AssignmentSetup.mount(el('editSessionSetup'), 'edit');
    function openSetup() {
        closeMenus();
        el('setupFormError').textContent = '';
        editSetup.fill((data && data.session.settings) || {});
        el('setupDialog').showModal();
    }
    el('editSetupButton').addEventListener('click', openSetup);
    document.addEventListener('click', function(e) { if (e.target.closest('[data-edit-setup]')) openSetup(); });
    el('setupDialog').addEventListener('click', function(e) { if (e.target.closest('[data-close-setup]')) el('setupDialog').close(); });
    el('setupForm').addEventListener('submit', async function(e) {
        e.preventDefault();
        var button = e.submitter; button.disabled = true;
        var r = await fetch('/api/sessions/' + sid + '/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(editSetup.read()) });
        var d = await r.json().catch(function() { return {}; });
        button.disabled = false;
        if (!r.ok) { el('setupFormError').textContent = d.error || 'The setup could not be saved.'; return; }
        el('setupDialog').close();
        var scored = (data.repositories || []).filter(function(x) { return x.status === 'Completed'; }).length;
        window.toast('Setup saved.' + (scored ? ' Re-evaluate the ' + plural(scored, 'scored repository', 'scored repositories') + ' to apply it.' : ''));
        load(true);
    });
    el('bulkEvaluateButton').addEventListener('click', bulkEvaluate);
    el('clearSelectionButton').addEventListener('click', function() { selected.clear(); renderRepositories(); });
    el('selectAll').addEventListener('change', function(e) {
        visible.forEach(function(r) { if (e.target.checked) selected.add(r.id); else selected.delete(r.id); });
        renderRepositories();
    });
    el('filterChips').addEventListener('click', function(e) { var b = e.target.closest('[data-filter]'); if (b) setFilter(b.dataset.filter); });
    el('repositorySearch').addEventListener('input', function(e) { query = e.target.value.trim().toLowerCase(); pageNum = 1; renderRepositories(); });
    el('repositorySort').addEventListener('change', function(e) { sort = e.target.value; renderRepositories(); });
    el('previousPage').onclick = function() { pageNum--; renderRepositories(); };
    el('nextPage').onclick = function() { pageNum++; renderRepositories(); };

    el('repositoryForm').addEventListener('submit', async function(e) {
        e.preventDefault();
        var formError = el('repositoryFormError');
        formError.textContent = '';
        var resp = await fetch('/api/sessions/' + sid + '/repositories', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ repositories: [{ repo_url: el('repositoryUrl').value, roll_number: el('rollNumber').value }] })
        });
        var d = await resp.json().catch(function() { return {}; });
        if (!resp.ok) { formError.textContent = d.error || 'The repository could not be added.'; return; }
        el('repositoryDialog').close();
        e.target.reset();
        window.toast('Repository added');
        load(true);
    });

    // ── Add repositories: one by hand, or many from an Excel/CSV sheet ──
    var dialog = el('repositoryDialog');
    var importRows = [];
    function setAddMode(mode) {
        ['one', 'bulk'].forEach(function(m) {
            var tab = dialog.querySelector('[data-add-mode="' + m + '"]');
            tab.setAttribute('aria-selected', String(m === mode));
            tab.tabIndex = m === mode ? 0 : -1;
        });
        el('repositoryForm').hidden = mode !== 'one';
        el('bulkImport').hidden = mode !== 'bulk';
    }
    function resetImport() {
        importRows = [];
        el('importFile').value = '';
        el('importError').textContent = '';
        el('importPreview').hidden = true;
        el('importRows').innerHTML = '';
        el('importConfirm').disabled = true;
        el('importConfirm').textContent = 'Add repositories';
        el('dropZoneTitle').textContent = 'Choose a file or drop it here';
        el('dropZone').classList.remove('has-file');
    }
    el('addRepositoryButton').addEventListener('click', function() {
        el('repositoryFormError').textContent = '';
        resetImport(); setAddMode('one'); dialog.showModal(); el('repositoryUrl').focus();
    });
    dialog.addEventListener('click', function(e) {
        if (e.target.closest('[data-close-dialog]')) { dialog.close(); return; }
        var mode = e.target.closest('[data-add-mode]');
        if (mode) setAddMode(mode.dataset.addMode);
    });
    dialog.querySelector('.segmented').addEventListener('keydown', function(e) {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        var next = el('addModeOne').getAttribute('aria-selected') === 'true' ? 'bulk' : 'one';
        setAddMode(next); dialog.querySelector('[data-add-mode="' + next + '"]').focus();
    });

    async function previewFile(file) {
        if (!file) return;
        resetImport();
        el('dropZoneTitle').textContent = file.name;
        el('dropZone').classList.add('has-file');
        el('importConfirm').textContent = 'Checking…';
        var form = new FormData(); form.append('file', file);
        try {
            var r = await fetch('/api/sessions/' + sid + '/repositories/import-preview', { method: 'POST', body: form });
            var d = await r.json().catch(function() { return {}; });
            el('importConfirm').textContent = 'Add repositories';
            if (!r.ok) { el('importError').textContent = d.error || 'The file could not be read.'; return; }
            importRows = d.rows;
            el('importSummary').innerHTML = '<b>' + d.ready + '</b> ready to add' +
                (d.problems ? ' · <span class="import-bad">' + d.problems + (d.problems === 1 ? ' row has a problem and will be skipped' : ' rows have problems and will be skipped') + '</span>' : '');
            // Problems first, so they're seen without scrolling.
            var sorted = importRows.slice().sort(function(a, b) { return (!!b.error - !!a.error) || (a.row - b.row); });
            el('importRows').innerHTML = sorted.map(function(row) {
                return '<tr class="' + (row.error ? 'is-bad' : '') + '"><td>' + row.row + '</td><td>' + esc(row.roll_number || '—') + '</td><td class="import-url">' + esc(row.repo_url || '—') + '</td>' +
                    '<td>' + (row.error ? '<span class="import-bad">' + esc(row.error) + '</span>' : '<span class="import-ok">Ready</span>') + '</td></tr>';
            }).join('');
            el('importPreview').hidden = false;
            el('importConfirm').disabled = !d.ready;
            el('importConfirm').textContent = d.ready ? 'Add ' + d.ready + (d.ready === 1 ? ' repository' : ' repositories') : 'Nothing to add';
        } catch (err) {
            el('importConfirm').textContent = 'Add repositories';
            el('importError').textContent = 'The file could not be uploaded. Check your connection and try again.';
        }
    }
    el('importFile').addEventListener('change', function(e) { previewFile(e.target.files[0]); });
    ['dragenter', 'dragover'].forEach(function(t) { el('dropZone').addEventListener(t, function(e) { e.preventDefault(); el('dropZone').classList.add('is-over'); }); });
    ['dragleave', 'drop'].forEach(function(t) { el('dropZone').addEventListener(t, function(e) { e.preventDefault(); el('dropZone').classList.remove('is-over'); }); });
    el('dropZone').addEventListener('drop', function(e) { previewFile(e.dataTransfer.files[0]); });

    el('importConfirm').addEventListener('click', async function() {
        var ready = importRows.filter(function(r) { return !r.error; });
        if (!ready.length) return;
        var button = el('importConfirm');
        button.disabled = true;
        button.textContent = 'Adding ' + ready.length + '…';
        try {
            var r = await fetch('/api/sessions/' + sid + '/repositories', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ repositories: ready.map(function(x) { return { repo_url: x.repo_url, roll_number: x.roll_number }; }) })
            });
            var d = await r.json().catch(function() { return {}; });
            if (!r.ok) { el('importError').textContent = d.error || 'The repositories could not be added.'; button.disabled = false; button.textContent = 'Try again'; return; }
            var n = (d.repositories || []).length;
            dialog.close();
            window.toast('Added ' + n + (n === 1 ? ' repository' : ' repositories') + (n < ready.length ? ' (' + (ready.length - n) + ' were already in the session)' : '') + '. Press Evaluate to mark them.');
            load(true);
        } catch (err) {
            el('importError').textContent = 'The repositories could not be added. Check your connection and try again.';
            button.disabled = false; button.textContent = 'Try again';
        }
    });

    // Refresh every 5 s so running evaluations update; unchanged data is not re-rendered.
    setInterval(function() { if (!document.hidden) load(false); }, 5000);
    load(true);
});
