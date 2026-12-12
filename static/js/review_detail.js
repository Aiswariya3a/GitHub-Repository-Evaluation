// Review tab: the instructor checks the AI's score for each rubric criterion and keeps or replaces it.
document.addEventListener('DOMContentLoaded', function() {
    var panel = document.getElementById('reviewPanelContent');
    if (!panel) return;
    var page = document.getElementById('repositoryPage');
    var sessionId = page && page.dataset.sessionId;
    var repoId = page && page.dataset.repositoryId;
    if (!sessionId || !repoId) { panel.innerHTML = '<p class="empty-state">This page is missing its repository. Open it again from the session.</p>'; return; }

    var esc = window.esc;
    var reviewData = null;
    var openKey = null;          // the criterion whose card is open
    var drafts = {};             // unsaved scores typed by the instructor, by "C1.key"
    var reasons = {};            // unsaved reasons, by "C1.key"
    var reviewStarted = false;
    var saving = false;

    function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }
    function humanize(key) { var t = String(key || '').replace(/[_-]+/g, ' ').trim(); return t ? t.charAt(0).toUpperCase() + t.slice(1) : 'Unnamed'; }
    function fmt(n) { return Number(n).toFixed(Number(n) % 1 ? 1 : 0); }
    function keyOf(item) { return item.category_code + '.' + item.criterion_key; }
    function changed() { document.dispatchEvent(new Event('review-changed')); }

    // The AI's own score for each criterion: once overridden, the stored score is the instructor's,
    // so the first override's original score is the AI's.
    function aiOriginals() {
        var map = {};
        (reviewData.overrides || []).slice().sort(function(a, b) { return new Date(a.created_at) - new Date(b.created_at); })
            .forEach(function(o) { if (!(o.criterion_key in map)) map[o.criterion_key] = Number(o.original_score); });
        return map;
    }

    // Rubric criteria with the stored result for each; flagged ones first.
    function buildCriterionList() {
        var ev = reviewData && reviewData.evaluation;
        if (!ev) return [];
        var results = ev.criterion_results || [];
        var low = new Set(ev.low_confidence_criteria || []);
        var originals = aiOriginals();
        var cats = (reviewData.rubric && reviewData.rubric.categories) || [];
        var list = [];
        var add = function(cat, crit, r, order) {
            var item = {
                category_code: cat.code, category_name: cat.name || humanize(cat.code),
                criterion_key: crit.criterion_key, criterion_name: crit.name && crit.name !== crit.criterion_key ? crit.name : humanize(crit.criterion_key),
                max_score: Number(crit.max_score || (r && r.max_score) || 0), description: crit.description || '',
                score: r ? Number(r.score) : null, confidence: r ? r.confidence : null,
                evidence: r ? (r.evidence || []) : [], remarks: r ? (r.remarks || '') : '',
                overridden: !!(r && r.overridden), not_evaluated: !r || !!r.not_evaluated, order: order,
            };
            var k = keyOf(item);
            item.ai_score = item.not_evaluated && !(k in originals) ? null : (k in originals ? originals[k] : item.score);
            item.flagged = item.not_evaluated || low.has(k) || (item.confidence != null && Number(item.confidence) < 0.5) || !!(r && r.confidence_warning);
            list.push(item);
        };
        if (cats.length) {
            var order = 0;
            cats.forEach(function(cat) {
                (cat.criteria || []).forEach(function(crit) {
                    add(cat, crit, results.find(function(r) { return r.criterion_key === crit.criterion_key && r.category_code === cat.code; }), order++);
                });
            });
        } else {
            results.forEach(function(r, i) { add({ code: r.category_code }, { criterion_key: r.criterion_key, name: r.name, max_score: r.max_score }, r, i); });
        }
        return list.sort(function(a, b) { return (b.flagged - a.flagged) || (a.order - b.order); });
    }

    // Scored with criteria that belong to none of the rubric's categories.
    function rubricMismatch() {
        var ev = reviewData.evaluation || {};
        var results = ev.criterion_results || [];
        var cats = (reviewData.rubric && reviewData.rubric.categories) || [];
        if (!results.length || !cats.length) return false;
        return !results.some(function(r) {
            return cats.some(function(c) { return c.code === r.category_code && (c.criteria || []).some(function(k) { return k.criterion_key === r.criterion_key; }); });
        });
    }

    function draftValue(item) { return drafts[keyOf(item)]; }
    // What the input should hold: a draft, else the saved score, else the AI's score.
    function inputValue(item) {
        var d = draftValue(item);
        if (d !== undefined) return d;
        if (item.overridden) return item.score;
        return item.ai_score;
    }
    function validate(item, value) {
        if (value === '' || value === null || value === undefined || isNaN(Number(value))) return 'Enter a score from 0 to ' + fmt(item.max_score) + '.';
        var n = Number(value);
        if (n < 0 || n > item.max_score) return 'Max is ' + fmt(item.max_score) + '. Enter a score from 0 to ' + fmt(item.max_score) + '.';
        return '';
    }

    function startReview() {
        if (reviewStarted || !reviewData.queue || reviewData.queue.status !== 'pending') return Promise.resolve();
        reviewStarted = true;
        return fetch('/api/reviews/' + sessionId + '/' + repoId + '/start', { method: 'POST' }).catch(function() {});
    }

    async function loadReviewData() {
        try {
            var r = await fetch('/api/reviews/' + sessionId + '/' + repoId);
            if (!r.ok) { panel.innerHTML = '<p class="empty-state">The review could not be loaded. Refresh the page to try again.</p>'; return; }
            reviewData = await r.json();
            renderReviewPanel();
        } catch (err) {
            panel.innerHTML = '<p class="empty-state">The review could not be loaded. Check your connection and refresh the page.</p>';
        }
    }

    function scoreBar(value, max) {
        var pct = max > 0 && value != null ? Math.max(0, Math.min(100, Number(value) / max * 100)) : 0;
        return '<span class="rc-bar" aria-hidden="true"><span style="width:' + pct + '%"></span></span>';
    }

    function cardHtml(item) {
        var k = keyOf(item);
        var isOpen = k === openKey;
        var value = inputValue(item);
        var hasDraft = draftValue(item) !== undefined;
        var differs = value !== null && value !== undefined && value !== '' && item.ai_score !== null && Number(value) !== Number(item.ai_score);
        var shown = item.overridden ? item.score : item.ai_score;
        var state = item.overridden ? (Number(item.score) !== Number(item.ai_score) ? 'Changed by you' : 'Kept AI score')
            : item.not_evaluated ? 'Not scored by the AI' : item.flagged ? 'Flagged by the AI' : '';
        var html = '<div class="rc-card' + (isOpen ? ' rc-open' : '') + (item.overridden ? ' rc-checked' : '') + '" data-key="' + esc(k) + '">' +
            '<button type="button" class="rc-header" data-open="' + esc(k) + '" aria-expanded="' + isOpen + '">' +
            '<span class="rc-meta"><strong>' + esc(item.criterion_name) + '</strong><span class="rc-cat">' + esc(item.category_name) + (state ? ' · ' + state : '') + '</span></span>' +
            '<span class="rc-score-num">' + (shown == null ? '—' : fmt(shown)) + ' / ' + fmt(item.max_score) + '</span>' + scoreBar(shown, item.max_score) +
            '<span class="rc-arrow" aria-hidden="true">' + (isOpen ? '▲' : '▼') + '</span></button>';
        if (!isOpen) return html + '</div>';
        var error = hasDraft ? validate(item, value) : (item.ai_score === null && !item.overridden ? validate(item, value) : '');
        var conf = item.confidence == null || item.not_evaluated ? ''
            : '<span class="c-conf ' + (item.confidence >= 0.7 ? 'high' : item.confidence >= 0.5 ? 'medium' : 'low') + '">' + (item.confidence >= 0.7 ? 'AI confident' : item.confidence >= 0.5 ? 'AI fairly sure' : 'AI unsure: please check') + '</span>';
        var evidence = item.evidence.length
            ? item.evidence.map(function(e) { return '<li>' + esc(e) + '</li>'; }).join('')
            : '<li class="rc-ev-none">Nothing recorded</li>';
        var inputId = 'score-' + k.replace(/[^A-Za-z0-9_-]/g, '-');
        html += '<div class="rc-body">' +
            (item.description ? '<div class="rc-ask"><strong>What the rubric asks for</strong><p>' + esc(item.description) + '</p></div>' : '') +
            '<div class="rc-ai">' +
            '<div class="rc-ai-left"><span class="rc-ai-label">AI score</span><span class="rc-ai-value">' + (item.ai_score == null ? 'Not scored' : fmt(item.ai_score) + ' <small>/ ' + fmt(item.max_score) + '</small>') + '</span>' + conf + '</div>' +
            '<div class="rc-ai-right">' + (item.not_evaluated && item.ai_score == null
                ? '<p class="rc-note">The AI could not score this criterion, so it counts as 0. Read the repository and enter your own score.</p>'
                : (item.remarks ? '<div class="rc-reasoning"><strong>Why?</strong><p>' + esc(item.remarks) + '</p></div>' : '')) + '</div>' +
            '</div>' +
            '<div class="rc-evidence"><strong>What the AI looked at</strong><ul>' + evidence + '</ul></div>' +
            '<div class="rc-instructor-box">' +
            '<div class="rc-instructor-row"><label for="' + inputId + '">Your score</label>' +
            '<input id="' + inputId + '" type="number" class="rc-instructor-input' + (differs ? ' rc-changed' : '') + '" step="0.5" min="0" max="' + item.max_score + '" inputmode="decimal" ' +
            'value="' + (value == null ? '' : esc(value)) + '" data-fk="' + esc(k) + '" data-ai="' + (item.ai_score == null ? '' : item.ai_score) + '" data-max="' + item.max_score + '"' +
            (error ? ' aria-invalid="true" aria-describedby="' + inputId + '-error"' : '') + '>' +
            '<span class="rc-max-label">out of ' + fmt(item.max_score) + '</span></div>' +
            (error ? '<p class="rc-error" id="' + inputId + '-error" role="alert">' + error + '</p>' : '') +
            (differs || item.ai_score === null
                ? '<div class="rc-reason-box"><label for="' + inputId + '-reason">Reason' + (item.ai_score === null ? ' (optional)' : ' for changing the AI’s score') + '</label><textarea id="' + inputId + '-reason" rows="2" placeholder="What did you see in the repository?" data-fk="' + esc(k) + '">' + esc(reasons[k] || '') + '</textarea></div>'
                : '') +
            '<div class="rc-actions"><button type="button" class="primary-btn rc-approve-btn" data-approve="' + esc(k) + '"' + (error || saving ? ' disabled' : '') + '>' +
            (item.overridden ? 'Save score' : differs || item.ai_score === null ? 'Save my score' : 'Keep AI score') + '</button>' +
            (item.overridden && Number(item.score) !== Number(item.ai_score) && item.ai_score !== null
                ? '<button type="button" class="secondary-btn" data-revert="' + esc(k) + '">Revert to AI score (' + fmt(item.ai_score) + ')</button>' : '') +
            '</div></div></div>';
        return html + '</div>';
    }

    function renderReviewPanel() {
        var ev = reviewData.evaluation || {};
        var criteria = buildCriterionList();
        if (!reviewData.evaluation || !criteria.length) {
            panel.innerHTML = '<p class="empty-state">There is nothing to review: this repository has no AI scores. Repositories the AI is unsure about are sent to review automatically after evaluation.</p>';
            return;
        }
        if (rubricMismatch()) {
            panel.innerHTML = '<div class="grading-banner is-risk" role="alert"><div><strong>These scores can’t be reviewed</strong><p>The result was scored with criteria from a different rubric than ' +
                esc((reviewData.rubric && reviewData.rubric.name) || 'the one it is recorded against') + '. Use “Evaluate again” at the top of the page to mark it with the session’s rubric, then review it here.</p></div></div>';
            return;
        }
        var done = criteria.filter(function(c) { return c.overridden; }).length;
        var flagged = criteria.filter(function(c) { return c.flagged && !c.overridden; });
        var rest = criteria.filter(function(c) { return !c.flagged && !c.overridden; });
        var status = reviewData.queue && reviewData.queue.status;
        if (!openKey || !criteria.some(function(c) { return keyOf(c) === openKey; })) {
            var first = flagged[0] || rest[0];
            openKey = first ? keyOf(first) : null;
        }

        var html = '';
        if (status === 'reviewed' || done === criteria.length) {
            html += '<div class="rc-finish" role="status"><div><strong>Review complete</strong><p>Final mark <b>' + fmt(Number(ev.normalized_to_20 || 0).toFixed(1)) + '/20</b> · ' +
                Number(ev.total_score || 0).toFixed(1) + ' of ' + fmt(ev.max_score || 0) + ' rubric points · ' +
                plural(criteria.filter(function(c) { return c.overridden && Number(c.score) !== Number(c.ai_score); }).length, 'score') + ' changed by you</p></div>' +
                '<a class="primary-btn" id="nextInQueue" href="/reviews" hidden>Next in queue →</a></div>';
        }
        html += '<div class="review-progress-bar"><div class="rpb-label"><strong>' + done + '</strong> of <strong>' + criteria.length + '</strong> criteria checked' +
            (flagged.length ? ' · <span class="rpb-remaining">' + plural(flagged.length, 'flagged criterion', 'flagged criteria') + ' left</span>' : '') + '</div>' +
            '<div class="rpb-track"><span class="rpb-fill" style="width:' + Math.round(done / criteria.length * 100) + '%"></span></div></div>';

        if (flagged.length) html += '<h3 class="rc-group">Flagged by the AI <span class="count-pill">' + flagged.length + '</span></h3><div class="review-accordion">' + flagged.map(cardHtml).join('') + '</div>';
        if (rest.length) {
            html += '<div class="rc-group-row"><h3 class="rc-group">The AI was confident <span class="count-pill">' + rest.length + '</span></h3>' +
                '<button type="button" class="secondary-btn" id="acceptRest"' + (saving ? ' disabled' : '') + '>Keep the AI’s score for all ' + rest.length + '</button></div>' +
                '<div class="review-accordion">' + rest.map(cardHtml).join('') + '</div>';
        }
        var checked = criteria.filter(function(c) { return c.overridden; });
        if (checked.length) html += '<h3 class="rc-group">Checked <span class="count-pill">' + checked.length + '</span></h3><div class="review-accordion">' + checked.map(cardHtml).join('') + '</div>';

        html += '<div class="rc-overall"><div class="rc-overall-left"><span class="rc-overall-label">Mark (saved)</span>' +
            '<span class="rc-overall-value">' + Number(ev.normalized_to_20 || 0).toFixed(1) + ' <small>/ 20</small></span>' +
            '<span class="rc-overall-norm">' + Number(ev.total_score || 0).toFixed(1) + ' of ' + fmt(ev.max_score || 0) + ' rubric points, scaled to 20</span></div>' +
            '<div class="rc-overall-right"><span class="rc-auto-badge">Updates each time you save a score</span></div></div>';

        var audit = reviewData.audit || [];
        if (audit.length) {
            html += '<div class="rc-history"><button type="button" class="rc-history-toggle" aria-expanded="false">History <span class="rc-history-count">' + audit.length + '</span></button><div class="rc-history-body">' +
                audit.map(function(entry) {
                    return '<div class="audit-entry"><div class="audit-dot"></div><div class="audit-body"><span class="audit-action">' + esc(humanize(entry.action)) + '</span>' +
                        (entry.old_value || entry.new_value ? '<span class="audit-diff">' + esc(entry.old_value) + ' → ' + esc(entry.new_value) + '</span>' : '') +
                        (entry.reasoning ? '<p class="audit-reason">' + esc(entry.reasoning) + '</p>' : '') +
                        '<span class="audit-meta">' + esc(entry.performed_by) + ' · ' + window.date(entry.created_at) + '</span></div></div>';
                }).join('') + '</div></div>';
        }
        panel.innerHTML = html;
        if (status === 'reviewed' || done === criteria.length) findNextInQueue();
    }

    async function findNextInQueue() {
        try {
            var d = await (await fetch('/api/reviews/' + sessionId)).json();
            var next = (d.queue || []).find(function(q) { return q.status !== 'reviewed' && String(q.repository_id) !== String(repoId); });
            var link = document.getElementById('nextInQueue');
            if (!link) return;
            if (next) { link.href = '/sessions/' + sessionId + '/repositories/' + next.repository_id + '?tab=review'; link.textContent = 'Next to review: ' + next.roll_number + ' →'; }
            else { link.href = '/sessions/' + sessionId; link.textContent = 'All reviews in this session are done. Back to the session'; }
            link.hidden = false;
        } catch (e) { /* the link stays hidden */ }
    }

    function save(item, score, reason) {
        return fetch('/api/reviews/' + sessionId + '/' + repoId + '/override', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ criterion_key: keyOf(item), overridden_score: Number(score), reasoning: reason || '', performed_by: 'instructor' })
        }).then(async function(r) {
            if (!r.ok) { var body = await r.json().catch(function() { return {}; }); throw new Error(body.error || 'The score could not be saved. Try again.'); }
        });
    }

    async function finishIfComplete() {
        await loadReviewData();
        var criteria = buildCriterionList();
        if (criteria.length && criteria.every(function(c) { return c.overridden; }) && reviewData.queue && reviewData.queue.status !== 'reviewed') {
            await fetch('/api/reviews/' + sessionId + '/' + repoId + '/complete', { method: 'POST' }).catch(function() {});
            await loadReviewData();
            window.toast('Review complete. The mark is final.');
        }
        changed();
    }

    async function approve(key) {
        var item = buildCriterionList().find(function(c) { return keyOf(c) === key; });
        if (!item) return;
        var value = inputValue(item);
        var error = validate(item, value);
        if (error) { window.toast(error, 'error'); return; }
        var differs = item.ai_score === null || Number(value) !== Number(item.ai_score);
        var reason = (reasons[key] || '').trim();
        if (differs && item.ai_score !== null && !reason) { window.toast('Add a reason for changing the AI’s score.', 'error'); focusReason(key); return; }
        saving = true; renderReviewPanel();
        try {
            await startReview();
            await save(item, value, reason || (differs ? 'Scored by instructor' : ''));
            delete drafts[key]; delete reasons[key];
            window.toast(esc(item.criterion_name) + (differs ? ': your score saved' : ': AI score kept'));
            var list = buildCriterionList().filter(function(c) { return !c.overridden && keyOf(c) !== key; });
            openKey = list.length ? keyOf(list[0]) : null;
        } catch (e) { window.toast(esc(e.message), 'error'); }
        saving = false;
        await finishIfComplete();
    }

    async function acceptRest() {
        var rest = buildCriterionList().filter(function(c) { return !c.flagged && !c.overridden && c.ai_score !== null; });
        if (!rest.length) return;
        if (!await window.confirmAction('Keep the AI’s score for ' + plural(rest.length, 'criterion', 'criteria') + ' it was confident about? You can still change any of them afterwards.', 'Keep AI scores')) return;
        saving = true; renderReviewPanel();
        try {
            await startReview();
            for (var i = 0; i < rest.length; i++) await save(rest[i], rest[i].ai_score, '');
            window.toast('Kept the AI’s score for ' + plural(rest.length, 'criterion', 'criteria'));
        } catch (e) { window.toast(esc(e.message), 'error'); }
        saving = false;
        await finishIfComplete();
    }

    async function revert(key) {
        var item = buildCriterionList().find(function(c) { return keyOf(c) === key; });
        if (!item || item.ai_score === null) return;
        if (!await window.confirmAction('Put ' + item.criterion_name + ' back to the AI’s score of ' + fmt(item.ai_score) + '?', 'Revert score')) return;
        try { await save(item, item.ai_score, 'Reverted to the AI score'); window.toast(esc(item.criterion_name) + ': reverted to the AI score'); }
        catch (e) { window.toast(esc(e.message), 'error'); }
        await finishIfComplete();
    }

    function focusReason(key) {
        var t = panel.querySelector('textarea[data-fk="' + CSS.escape(key) + '"]');
        if (t) t.focus();
    }

    panel.addEventListener('click', function(e) {
        var open = e.target.closest('[data-open]');
        if (open) {
            openKey = openKey === open.dataset.open ? null : open.dataset.open;
            renderReviewPanel();
            var card = panel.querySelector('.rc-card.rc-open');
            if (card) card.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            return;
        }
        var a = e.target.closest('[data-approve]');
        if (a) { approve(a.dataset.approve); return; }
        var r = e.target.closest('[data-revert]');
        if (r) { revert(r.dataset.revert); return; }
        if (e.target.closest('#acceptRest')) { acceptRest(); return; }
        var h = e.target.closest('.rc-history-toggle');
        if (h) { var on = h.parentElement.classList.toggle('rc-history-open'); h.setAttribute('aria-expanded', String(on)); }
    });
    // A typed score is validated when it changes; the card re-renders to show the reason box or the error.
    panel.addEventListener('change', function(e) {
        if (!e.target.matches('.rc-instructor-input')) return;
        drafts[e.target.dataset.fk] = e.target.value.trim();
        renderReviewPanel();
        var input = panel.querySelector('.rc-instructor-input[data-fk="' + CSS.escape(e.target.dataset.fk) + '"]');
        var reason = panel.querySelector('textarea[data-fk="' + CSS.escape(e.target.dataset.fk) + '"]');
        (reason || input).focus();
    });
    panel.addEventListener('input', function(e) {
        if (e.target.matches('textarea[data-fk]')) reasons[e.target.dataset.fk] = e.target.value;
    });
    panel.addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && e.target.matches('.rc-instructor-input')) { e.target.blur(); }
    });

    loadReviewData();
});
