/**
 * repository.js — Repository detail page JavaScript
 *
 * Handles ingestion tab, evaluation detail tab, collaboration tab,
 * low-confidence indicators, and all existing repository detail page logic.
 *
 * Extracted from inline <script> block in repository_detail.html.
 */

document.addEventListener('DOMContentLoaded', () => {
    const page = document.getElementById('repositoryPage');
    if (!page) return;
    const sid = page.dataset.sessionId;
    const rid = page.dataset.repositoryId;

    let repository = null;

    // ---- Shared utilities ----

    const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

    const empty = (title, text) => `<div class="polished-empty"><span>\u25C7</span><strong>${title}</strong><p>${text}</p></div>`;

    // ---- New tab renderers ----

    function renderIngestionTab(ingestion) {
        const container = document.getElementById('ingestionContent');
        if (!container) return;
        if (!ingestion || !ingestion.files || !ingestion.files.length) {
            container.innerHTML = empty('No ingestion data', 'Ingestion snapshot not available for this repository.');
            return;
        }

        const rs = ingestion.repo_stats || {};
        const langBreak = rs.language_breakdown || {};

        const langEntries = Object.entries(langBreak)
            .map(([lang, count]) => `<span class="topic-tag">${esc(lang)}: ${count} files</span>`)
            .join('');
        const langSummary = langEntries ? `<div class="repo-topics" style="margin-bottom:16px">${langEntries}</div>` : '';

        const fileRows = (ingestion.files || []).map(f => {
            const loc = f.loc || f.code_loc || 0;
            return `<div class="file-row">
                <span class="file-lang">${esc(f.language || 'unknown')}</span>
                <span class="file-path">${esc(f.path)}</span>
                <span class="file-loc">${loc} lines</span>
            </div>`;
        }).join('');

        container.innerHTML = langSummary + `<div class="file-list">${fileRows}</div>`;
    }

    // ---- Marks, flags and rubric names: one definition for every tab ----

    function humanize(key) {
        const text = String(key || '').replace(/[_-]+/g, ' ').trim();
        return text ? text.charAt(0).toUpperCase() + text.slice(1) : 'Unnamed';
    }

    // Category and criterion names from the rubric (the session's rubric too, when the result used another).
    function rubricNames() {
        const names = { cat: {}, crit: {} };
        [repository && repository.session_rubric, repository && repository.rubric].forEach(rb => {
            ((rb && rb.categories) || []).forEach(cat => {
                if (cat.name) names.cat[cat.code] = cat.name;
                (cat.criteria || []).forEach(c => { if (c.name) names.crit[cat.code + '.' + c.criterion_key] = c.name; });
            });
        });
        return names;
    }
    function categoryLabel(code) { return rubricNames().cat[code] || humanize(code); }
    function criterionLabel(cr) {
        const name = rubricNames().crit[(cr.category_code || '') + '.' + cr.criterion_key] || cr.name;
        return name && name !== cr.criterion_key ? name : humanize(cr.criterion_key);
    }

    function isNotScored(cr) { return cr.not_evaluated && !cr.overridden; }

    // Criteria an instructor should check: flagged as low confidence or not scored, and not yet reviewed.
    function flaggedCriteria(ev) {
        const criteria = (ev && ev.criterion_results) || [];
        const low = new Set((ev && ev.low_confidence_criteria) || []);
        return criteria.filter(cr => !cr.overridden && (cr.not_evaluated || low.has(cr.category_code + '.' + cr.criterion_key)
            || low.has(cr.criterion_key) || Number(cr.confidence || 0) < 0.5));
    }

    // The mark is the server's normalized score out of 20; the page never re-totals it.
    function markInfo() {
        const ev = repository.evaluation_result || {};
        const review = repository.review || {};
        const mark = review.mark ?? (ev.normalized_to_20 != null ? Number(ev.normalized_to_20) : null);
        return {
            mark: mark == null ? null : Number(mark),
            points: review.points ?? (ev.total_score != null ? Number(ev.total_score) : null),
            maxPoints: review.max_points ?? (ev.max_score != null ? Number(ev.max_score) : null),
            mismatch: !!review.rubric_mismatch,
            reviewStatus: review.review_status || null,
        };
    }
    function band(mark) { return mark == null ? 'No AI score' : mark >= 16 ? 'Strong' : mark >= 12 ? 'On track' : mark >= 8 ? 'Borderline' : 'At risk'; }
    function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }

    // One status for the repository, the same rule as its card on the session page.
    function repositoryStatusLabel() {
        const r = repository, m = markInfo();
        if (r.status === 'Evaluating') return 'Running';
        if (r.status === 'Failed') return 'Failed';
        if (r.status === 'Pending') return 'Not evaluated';
        if (m.mismatch) return 'Scored with another rubric';
        if (m.reviewStatus === 'in_review') return 'In review';
        if (m.reviewStatus === 'pending') return 'Awaiting review';
        if (m.reviewStatus === 'reviewed') return 'Reviewed';
        return band(m.mark);
    }

    function confidenceText(cr) {
        if (cr.overridden) return 'Reviewed';
        if (cr.not_evaluated) return 'Not scored';
        return Math.round(Number(cr.confidence || 0) * 100) + '% sure';
    }
    function confidenceClass(cr) {
        if (cr.overridden) return 'high';
        if (cr.not_evaluated) return 'low';
        const c = Number(cr.confidence || 0);
        return c >= 0.7 ? 'high' : c >= 0.5 ? 'medium' : 'low';
    }

    function evidenceHtml(items, id) {
        return `<div id="${id}" class="eval-evidence-body">${items.map(e => {
            const lines = String(e).split('\n');
            const rest = lines.slice(1).filter(Boolean).map(l => esc(l));
            return `<div class="eval-evidence-item">${rest.length ? `<strong>${esc(lines[0])}</strong>${rest.map(r => `<br>${r}`).join('')}` : esc(lines[0])}</div>`;
        }).join('')}</div>`;
    }

    function renderCriterionRow(cr, idx) {
        const evItems = cr.evidence || [];
        const evId = 'ev-' + idx;
        const notScored = isNotScored(cr);
        const score = notScored ? '<span class="muted">—</span>' : Number(cr.score || 0).toFixed(1);
        return `<div class="eval-criterion${notScored ? ' is-not-scored' : ''}">
            <span class="eval-criterion-name">${esc(criterionLabel(cr))}</span>
            <span class="eval-criterion-score">${score} <span class="max">/ ${Number(cr.max_score || 0).toFixed(0)}</span></span>
            <span class="eval-criterion-conf ${confidenceClass(cr)}">${confidenceText(cr)}</span>
            ${evItems.length ? `<button type="button" class="eval-evidence-toggle" aria-expanded="false" aria-controls="${evId}">${plural(evItems.length, 'evidence item')}</button>` : ''}
            ${notScored ? '<p class="eval-criterion-remark">The AI could not score this criterion. It counts as 0 until you mark it in Review.</p>'
                        : cr.remarks ? `<p class="eval-criterion-remark">${esc(cr.remarks)}</p>` : ''}
            ${evItems.length ? evidenceHtml(evItems, evId) : ''}
        </div>`;
    }

    function renderGradeSummary() {
        const host = document.getElementById('gradeSummaryHost');
        const ev = repository.evaluation_result;
        if (!host) return;
        if (!ev || !(ev.criterion_results || []).length) { host.innerHTML = ''; return; }
        const m = markInfo();
        const flagged = flaggedCriteria(ev);
        const notScored = (ev.criterion_results || []).filter(isNotScored);
        const rubric = repository.rubric;
        const reviewText = m.reviewStatus === 'reviewed' ? 'Reviewed: your scores replace the AI’s'
            : m.reviewStatus === 'in_review' ? 'In review'
            : m.reviewStatus === 'pending' ? 'Awaiting your review' : 'Not sent for review';
        const canReview = !m.mismatch && m.reviewStatus && m.reviewStatus !== 'reviewed';
        host.innerHTML = `<section id="gradeSummary" class="grade-summary" aria-label="Mark">
            <div class="grade-mark">
                <span class="grade-mark-label">AI mark${notScored.length ? ' <span class="grade-chip is-warn">Provisional</span>' : ''}</span>
                <span class="grade-mark-value">${m.mark == null ? '—' : m.mark.toFixed(1)}<small>/20</small></span>
                <span class="grade-mark-sub">${m.points != null && m.maxPoints ? Number(m.points).toFixed(1) + ' of ' + Number(m.maxPoints).toFixed(0) + ' rubric points · ' : ''}${esc(m.mismatch ? 'Scored with another rubric' : band(m.mark))}</span>
            </div>
            <dl class="grade-facts">
                <div><dt>Review</dt><dd>${reviewText}</dd></div>
                <div><dt>Flagged criteria</dt><dd>${flagged.length ? plural(flagged.length, 'criterion', 'criteria') + ': ' + flagged.slice(0, 3).map(c => esc(criterionLabel(c))).join(', ') + (flagged.length > 3 ? '…' : '') : 'None'}</dd></div>
                <div><dt>Rubric</dt><dd>${rubric ? `<a href="/rubrics/${rubric.version_id}">${esc(rubric.name)} · v${esc(rubric.version)}</a>` : '—'}</dd></div>
                <div><dt>Evaluated</dt><dd>${repository.evaluated_at ? window.date(repository.evaluated_at) : '—'}</dd></div>
            </dl>
            ${canReview ? '<div class="grade-actions"><button type="button" class="primary-btn" data-tab="review">Review scores</button></div>' : ''}
            <p class="grade-help">Criteria the AI was less than 50% sure about, or could not score, are flagged and the repository goes to your review queue. Scores you review replace the AI’s in the mark.</p>
        </section>`;
    }

    // What must be dealt with before this mark can be trusted, shown above every tab.
    // Checks from the session's assignment setup (late commits, extra contributors, AI signals...).
    // They don't change the mark; the ones marked "review" put the repository in the review queue.
    function assignmentChecksHtml(ev) {
        const checks = (ev && ev.assignment_checks) || [];
        if (!checks.length) return '';
        const review = checks.filter(c => c.level === 'review');
        return '<section class="assignment-checks' + (review.length ? ' has-review' : '') + '" aria-labelledby="checksTitle">' +
            '<h2 id="checksTitle">Assignment checks' + (review.length ? ' <span class="count-pill">' + review.length + ' to look at</span>' : '') + '</h2>' +
            '<ul>' + checks.map(c => '<li class="' + (c.level === 'review' ? 'is-review' : 'is-info') + '"><strong>' + esc(c.title) + '</strong><span>' + esc(c.detail || '') + '</span></li>').join('') + '</ul>' +
            '<p class="checks-help">From the session’s assignment setup. These don’t change the mark.</p></section>';
    }

    function renderGradingBanner() {
        const host = document.getElementById('gradingBanner');
        if (!host) return;
        const r = repository, ev = r.evaluation_result, m = markInfo();
        const sessionRubric = (r.session && r.session.rubric_name) || 'this session’s rubric';
        let tone = '', title = '', text = '', action = '';
        if (r.status === 'Failed') {
            tone = 'is-risk'; title = 'The evaluation failed';
            text = esc(r.error || 'The AI evaluation stopped before it finished.') + ' Evaluate it again once the cause is fixed.';
            action = '<button type="button" class="secondary-btn" data-run="evaluate">Evaluate again</button>';
        } else if (m.mismatch) {
            tone = 'is-risk'; title = 'Scored with another rubric';
            text = 'This result is recorded against ' + esc((r.rubric && r.rubric.name) || 'a different rubric') + ', but its scores use different criteria. Its scores can’t be reviewed until it is evaluated again against ' + esc(sessionRubric) + '.';
            action = '<button type="button" class="secondary-btn" data-run="reevaluate">Re-evaluate</button>';
        } else if (r.status === 'Completed' && !ev) {
            tone = 'is-info'; title = 'Imported record: no AI score';
            text = 'This repository was imported without an AI evaluation, so there is no mark or review here. Evaluate it to score it against ' + esc(sessionRubric) + '.';
            action = '<button type="button" class="secondary-btn" data-run="evaluate">Evaluate now</button>';
        } else if (ev) {
            const notScored = (ev.criterion_results || []).filter(isNotScored);
            if (notScored.length) {
                tone = 'is-warn'; title = plural(notScored.length, 'criterion', 'criteria') + ' not scored';
                text = 'The AI could not score ' + notScored.map(c => esc(criterionLabel(c))).join(', ') + '. ' + (notScored.length === 1 ? 'It counts' : 'They count') + ' as 0, so the mark is provisional until you mark ' + (notScored.length === 1 ? 'it' : 'them') + ' in Review.';
                action = '<button type="button" class="secondary-btn" data-tab="review">Mark in Review</button>';
            }
        }
        host.innerHTML = (title ? `<div class="grading-banner ${tone}" role="status"><div><strong>${title}</strong><p>${text}</p></div>${action}</div>` : '') +
            assignmentChecksHtml(ev);
    }

    function renderEvaluationDetailTab(evaluationResult) {
        const container = document.getElementById('evaluationContent');
        if (!container) return;
        if (!evaluationResult || !(evaluationResult.criterion_results || []).length) {
            container.innerHTML = empty('No scores yet', repository.status === 'Completed'
                ? 'This repository has no AI scores. Evaluate it to score each rubric criterion.'
                : 'Scores for each rubric criterion appear here after the evaluation finishes.');
            return;
        }
        const groups = {};
        evaluationResult.criterion_results.forEach(cr => { (groups[cr.category_code || 'other'] = groups[cr.category_code || 'other'] || []).push(cr); });
        const flaggedKeys = new Set(flaggedCriteria(evaluationResult).map(c => c.category_code + '.' + c.criterion_key));
        let html = '', catIdx = 0;
        for (const [catCode, items] of Object.entries(groups)) {
            const scored = items.filter(cr => !isNotScored(cr));
            const catTotal = scored.reduce((sum, cr) => sum + Number(cr.score || 0), 0);
            const catMax = items.reduce((sum, cr) => sum + Number(cr.max_score || 0), 0);
            const catPct = catMax > 0 ? catTotal / catMax * 100 : 0;
            const flagged = items.filter(cr => flaggedKeys.has(cr.category_code + '.' + cr.criterion_key)).length;
            const catId = 'cat-' + catIdx;
            const tone = catPct >= 70 ? 'var(--emerald)' : catPct >= 45 ? 'var(--amber)' : 'var(--red)';
            html += `<article class="eval-category" id="${catId}">
                <button type="button" class="eval-category-header" aria-expanded="false" aria-controls="${catId}-body">
                    <span class="eval-category-toggle" aria-hidden="true">▸</span>
                    <span class="eval-category-info">
                        <span class="eval-category-name">${esc(categoryLabel(catCode))}</span>
                        <span class="eval-category-meta">${plural(items.length, 'criterion', 'criteria')}${flagged ? ` · <span class="is-warn">${flagged} flagged</span>` : ''}</span>
                    </span>
                    <span class="eval-category-progress" aria-hidden="true"><span style="width:${catPct}%;background:${tone}"></span></span>
                    <span class="eval-category-score">${catTotal.toFixed(1)}<span class="max">/${catMax.toFixed(0)}</span></span>
                </button>
                <div class="eval-category-body" id="${catId}-body">${items.map((cr, i) => renderCriterionRow(cr, catIdx + '-' + i)).join('')}</div>
            </article>`;
            catIdx++;
        }
        container.innerHTML = html;
    }

    // What this tab measures against: individual or team work, and whether PRs were expected.
    function expectationNote(mode, setup, people, prsExpected) {
        if (!mode) {
            return '<p class="card-note is-warn collab-expect">This session has no assignment setup, so individual or team work is guessed from the number of contributors. Set it up from the session’s actions.</p>';
        }
        const parts = [];
        if (mode === 'individual') {
            parts.push('Individual assignment: one contributor is expected, so team-balance signals are not shown.');
            if (people > 1) parts.push('<strong>' + people + ' people committed</strong>; check whose work this is.');
        } else {
            const size = setup.team_size;
            parts.push('Team assignment' + (size ? ' of ' + size + ' students' : '') + ': every member is expected to commit.');
            if (size && people < size) parts.push('<strong>Only ' + people + ' of ' + size + ' committed.</strong>');
        }
        if (!prsExpected) parts.push('Pull requests were not required, so code review isn’t shown.');
        const warn = (mode === 'individual' && people > 1) || (mode === 'team' && setup.team_size && people < setup.team_size);
        return '<p class="card-note collab-expect' + (warn ? ' is-warn' : '') + '">' + parts.join(' ') + '</p>';
    }

    function renderCollaborationTab() {
        const container = document.getElementById('collaborationContent');
        if (!container) return;

        const gm = (repository.ingestion && repository.ingestion.github_metadata) || {};
        const insights = repository.insights || {};
        const ev = repository.evaluation_result || {};

        const contributors = (insights.contributors && insights.contributors.length)
            ? insights.contributors : (gm.contributors || []);
        const commits = (insights.commits && insights.commits.length)
            ? insights.commits : (gm.recent_commits || []);
        const prs = (insights.pull_requests && insights.pull_requests.length)
            ? insights.pull_requests : (gm.pull_requests || []);
        const issues = (insights.issues && insights.issues.length)
            ? insights.issues : (gm.issues || []);
        const collabTable = (insights.collaboration && insights.collaboration.length)
            ? insights.collaboration : [];

        const totalCommits = gm.commits_count || commits.length || 0;
        const totalContributors = contributors.length || 0;
        // The session's assignment setup decides what is expected; without it, guess from the contributor count.
        const setup = (repository.session && repository.session.settings) || {};
        const mode = setup.work_mode || null;
        const individual = mode === 'individual';
        const isSolo = individual || (!mode && totalContributors <= 1);
        const prsExpected = mode ? !!setup.git_workflow : true;

        if (!totalCommits && !totalContributors && !prs.length && !issues.length) {
            container.innerHTML = empty('No collaboration data', 'GitHub metadata unavailable. Ensure GITHUB_TOKEN is configured and the repository is accessible.');
            return;
        }

        // ---- Build all sections ----
        let html = '';

        // 1. KPI row — compact stat pills with secondary metrics
        const latestCommitDate = commits.length
            ? new Date(Math.max(...commits.filter(c => c.date).map(c => new Date(c.date)))).toLocaleDateString()
            : '\u2014';
        const mergedPRs = prs.filter(p => (p.state || '').toLowerCase() === 'merged' || p.merged).length;
        const openPRs = prs.filter(p => (p.state || '').toLowerCase() === 'open').length;
        const closedIssues = issues.filter(i => (i.state || '').toLowerCase() === 'closed').length;
        const openIssues = issues.filter(i => (i.state || '').toLowerCase() === 'open').length;
        const activeContributors = contributors.filter(c => (c.contributions || 0) > 0).length;

        html += '<div class="stat-pills">' +
            '<div class="stat-pill violet"><span class="stat-pill-value">' + totalCommits + '</span><span class="stat-pill-label">Total commits</span><span class="stat-pill-sub">Latest: ' + latestCommitDate + '</span></div>' +
            '<div class="stat-pill blue"><span class="stat-pill-value">' + (prs.length || gm.pull_requests_count || 0) + '</span><span class="stat-pill-label">Pull requests</span><span class="stat-pill-sub">' + openPRs + ' open \u00B7 ' + mergedPRs + ' merged</span></div>' +
            '<div class="stat-pill green"><span class="stat-pill-value">' + (issues.length || gm.issues_count || 0) + '</span><span class="stat-pill-label">Issues</span><span class="stat-pill-sub">' + openIssues + ' open \u00B7 ' + closedIssues + ' closed</span></div>' +
            '<div class="stat-pill amber"><span class="stat-pill-value">' + totalContributors + '</span><span class="stat-pill-label">Contributors</span><span class="stat-pill-sub">' + activeContributors + ' active</span></div>' +
        '</div>';

        html += expectationNote(mode, setup, totalContributors, prsExpected);

        // 2. Contribution Balance / Equity Waterfall (team work only)
        if (!individual) html += buildEquityWaterfall(contributors, totalCommits, isSolo && !mode);

        // 3. Contributor Cards
        html += buildContributorCards(contributors, commits, prs, totalCommits, isSolo);

        // 4. Collaboration Timeline
        html += buildTimeline(commits, contributors, isSolo);

        // 5. Collaboration Network (multi-contributor only)
        if (!isSolo) html += buildNetwork(contributors, commits);

        // 6. Code Review Participation (only when pull requests were expected)
        if (prsExpected) html += buildReviewSection(prs, contributors, isSolo);

        // 7. Teamwork signals (team work only)
        if (!individual) html += buildHealthScore(contributors, commits, prs, collabTable, isSolo);

        // 8. AI Collaboration Summary
        const collabAgent = ev.collaboration || {};
        if (collabAgent.summary) {
            html += '<article class="panel collaboration-summary"><div class="panel-header"><h2>Collaboration summary</h2></div>' +
                '<div class="ai-summary-body"><p>' + esc(collabAgent.summary) + '</p></div></article>';
        }

        container.innerHTML = html;
    }

    // ------------------------------------------------------------------
    //   Section: Equity Waterfall (Contribution Balance)
    // ------------------------------------------------------------------
    function buildEquityWaterfall(contributors, totalCommits, isSolo) {
        if (!contributors.length) return '';
        const totalContribs = contributors.reduce((s, c) => s + (c.contributions || 0), 0) || totalCommits;
        const bars = contributors.map(c => {
            const val = c.contributions || 0;
            const pct = totalContribs > 0 ? (val / totalContribs * 100) : 0;
            const flag = pct > 0 && pct < 10 ? '<span class="freeride-flag" title="Contributor made less than 10% of total work">&#9888; under 10%</span>' : '';
            return { name: c.login || c.author || c.name || 'Unknown', pct, val, flag };
        }).sort((a, b) => b.pct - a.pct);

        const gini = computeGini(bars.map(b => b.val));
        const giniLabel = gini > 0.4 ? 'high' : gini > 0.25 ? 'moderate' : 'low';
        const giniBadge = `<span class="gini-badge gini-${giniLabel}" title="Gini coefficient: 0 means everyone did equal work, 1 means one person did all of it.">Imbalance ${gini.toFixed(2)} <span class="sr-only">(Gini: 0 is equal work, 1 is one person)</span></span>`;

        const barHtml = bars.map(b => `
            <div class="equity-row">
                <span class="equity-name">${esc(b.name)}${b.flag}</span>
                <div class="equity-bar-track">
                    <div class="equity-bar-fill" style="width:${b.pct}%"></div>
                </div>
                <span class="equity-pct">${b.pct.toFixed(1)}%</span>
            </div>
        `).join('');

        const soloNote = isSolo ? '<p class="collab-note">Solo project \u2014 single contributor, full ownership.</p>' : '';
        const warning = gini > 0.4 ? '<p class="card-note is-warn">The work is unevenly shared (imbalance above 0.4): check that each member contributed.</p>' : '';

        return '<article class="panel"><div class="panel-header"><h2>Share of the work</h2>' + giniBadge + '</div>' +
            '<p class="collab-note">Each contributor’s share of commits. 0 imbalance means everyone did equal work; 1 means one person did all of it.</p>' +
            soloNote + warning +
            '<div class="equity-chart">' + barHtml + '</div></article>';
    }

    function computeGini(values) {
        if (!values.length) return 0;
        const sorted = values.slice().sort((a, b) => a - b);
        const n = sorted.length;
        const sum = sorted.reduce((s, v) => s + v, 0);
        if (sum === 0) return 0;
        let cum = 0;
        for (let i = 0; i < n; i++) cum += sorted[i] * (i + 1);
        return ((2 * cum) / (n * sum)) - ((n + 1) / n);
    }

    // ------------------------------------------------------------------
    //   Section: Contributor Cards
    // ------------------------------------------------------------------
    function buildContributorCards(contributors, commits, prs, totalCommits, isSolo) {
        if (!contributors.length && !commits.length) return '';

        const cards = contributors.length ? contributors.map(c => {
            const name = c.login || c.author || c.name || 'Unknown';
            const contribs = c.contributions || 0;
            const pct = totalCommits > 0 ? (contribs / totalCommits * 100) : 0;

            const byAuthor = commits.filter(cm => (cm.author || '').toLowerCase() === name.toLowerCase());
            const commitDates = byAuthor.map(cm => cm.date).filter(Boolean).map(d => new Date(d));
            const uniqueDays = new Set(commitDates.map(d => d.toDateString())).size;
            const recentDate = commitDates.length ? commitDates.sort((a, b) => b - a)[0] : null;

            const reviewed = prs.filter(p => (p.reviewer || '').toLowerCase() === name.toLowerCase()).length;
            const authored = prs.filter(p => (p.author || '').toLowerCase() === name.toLowerCase()).length;

            const density = uniqueDays > 0
                ? `<span class="contrib-density">Active ${uniqueDays} day${uniqueDays > 1 ? 's' : ''}</span>`
                : '';
            const lastActive = recentDate ? `<span class="contrib-last">Last: ${recentDate.toLocaleDateString()}</span>` : '';

            const spark = buildSparkline(commitDates);

            return `<article class="contrib-card">
                <div class="contrib-card-head">
                    <span class="contrib-avatar">${esc(name[0] || '?').toUpperCase()}</span>
                    <div>
                        <strong>${esc(name)}</strong>
                        <div class="contrib-meta">${density} ${lastActive}</div>
                    </div>
                    <span class="contrib-pct">${pct.toFixed(0)}%</span>
                </div>
                ${spark}
                <div class="contrib-stats">
                    <div><span>Commits</span><strong>${byAuthor.length || contribs}</strong></div>
                    <div><span>PRs authored</span><strong>${authored}</strong></div>
                    <div><span>PRs reviewed</span><strong>${reviewed}</strong></div>
                </div>
            </article>`;
        }).join('') : '';

        const soloMsg = isSolo && !contributors.length
            ? '<p class="collab-note">Solo project \u2014 all work attributed to the repository owner.</p>'
            : '';

        return '<article class="panel contrib-card-grid-wrapper"><div class="panel-header"><h2>Contributor profiles</h2></div>' +
            soloMsg +
            '<div class="contrib-card-grid">' + (cards || '<div class="polished-empty compact"><strong>No contributor data</strong><p>Contributor information not available for this repository.</p></div>') + '</div></article>';
    }

    function buildSparkline(dates) {
        if (!dates.length) return '<div class="contrib-spark"><span class="spark-empty">\u2014</span></div>';
        const dayBuckets = {};
        dates.forEach(d => { const k = d.toDateString(); dayBuckets[k] = (dayBuckets[k] || 0) + 1; });
        const counts = Object.values(dayBuckets);
        const max = Math.max(...counts, 1);
        const bars = counts.slice(-14).map(c => `<b style="height:${(c / max * 100).toFixed(0)}%"></b>`).join('');
        return '<div class="contrib-spark"><div class="sparkline">' + bars + '</div></div>';
    }

    // ------------------------------------------------------------------
    //   Section: Collaboration Timeline
    // ------------------------------------------------------------------
    function buildTimeline(commits, contributors, isSolo) {
        if (!commits.length) return '';

        const byDate = {};
        commits.forEach(c => {
            if (!c.date) return;
            const d = new Date(c.date).toDateString();
            if (!byDate[d]) byDate[d] = [];
            byDate[d].push(c);
        });

        const dates = Object.keys(byDate).sort((a, b) => new Date(a) - new Date(b));
        if (!dates.length) return '';

        const maxPerDay = Math.max(...dates.map(d => byDate[d].length), 1);
        const totalDays = dates.length;

        const byAuthor = {};
        contributors.forEach(c => { byAuthor[(c.login || c.author || c.name || '').toLowerCase()] = c; });
        const authorColors = ['#6366f1', 'var(--emerald)', 'var(--amber)', 'var(--red)', 'var(--blue)', '#a78bfa', '#f472b6', '#34d399'];
        let colorIdx = 0;
        const authorColorMap = {};
        contributors.forEach(c => {
            const key = (c.login || c.author || c.name || '').toLowerCase();
            if (key && !authorColorMap[key]) authorColorMap[key] = authorColors[colorIdx++ % authorColors.length];
        });

        const authorBands = contributors.map(c => {
            const key = (c.login || c.author || c.name || '').toLowerCase();
            const color = authorColorMap[key] || '#6366f1';
            const authorDates = commits.filter(cm => (cm.author || '').toLowerCase() === key).map(cm => new Date(cm.date).toDateString());
            const activeSet = new Set(authorDates);
            const band = dates.map(d => activeSet.has(d) ? 1 : 0);
            return { name: c.login || c.author || c.name || 'Unknown', color, band };
        });

        const ganttHtml = authorBands.map(a => `
            <div class="timeline-band-row">
                <span class="timeline-band-label" style="color:${a.color}">${esc(a.name)}</span>
                <div class="timeline-band-track">${a.band.map(active => `<span class="${active ? 'band-active' : 'band-empty'}" style="${active ? `background:${a.color}` : ''}"></span>`).join('')}</div>
            </div>
        `).join('');

        const activityBars = dates.map(d => {
            const count = byDate[d].length;
            const height = Math.max(4, (count / maxPerDay) * 38);
            return `<span class="timeline-activity-bar" style="height:${height}px;background:#818cf8;opacity:${0.3 + (count / maxPerDay) * 0.7}" title="${d}: ${count} commit${count > 1 ? 's' : ''}"></span>`;
        }).join('');

        const hasActivity = dates.length > 1
            ? '<div class="timeline-activity-bars">' + activityBars + '</div>'
            : '';

        const heatmap = dates.slice(-30).map(d => {
            const count = byDate[d].length;
            const intensity = Math.min(1, count / maxPerDay);
            const hue = 240 - (intensity * 200);
            return `<span class="heat-cell" style="background:hsla(${hue}, 70%, 50%, ${0.15 + intensity * 0.6})" title="${d}: ${count} commit${count > 1 ? 's' : ''}"></span>`;
        }).join('');

        const lastMinute = detectLastMinute(commits);
        const lastMinuteWarning = lastMinute
            ? `<div class="warning-strip">! ${lastMinute.pct}% of commits in final ${lastMinute.days} day${lastMinute.days > 1 ? 's' : ''} before deadline</div>`
            : '';

        return '<article class="panel"><div class="panel-header"><h2>Collaboration timeline</h2><span class="badge-muted">' + totalDays + ' active days</span></div>' +
            lastMinuteWarning +
            '<div class="timeline-gantt">' + ganttHtml + '</div>' +
            hasActivity +
            '<div class="timeline-heatmap"><span class="heat-label">Activity</span><div class="heat-track">' + heatmap + '</div></div></article>';
    }

    function detectLastMinute(commits) {
        const dated = commits.filter(c => c.date).map(c => ({ ...c, d: new Date(c.date) }));
        if (dated.length < 3) return null;
        const sorted = dated.sort((a, b) => a.d - b.d);
        const first = sorted[0].d;
        const last = sorted[sorted.length - 1].d;
        const span = (last - first) / (1000 * 60 * 60 * 24);
        if (span < 3) return null;
        const threshold = new Date(last.getTime() - 4 * 24 * 60 * 60 * 1000);
        const lastMin = sorted.filter(c => c.d >= threshold);
        const pct = Math.round(lastMin.length / sorted.length * 100);
        return pct > 40 ? { pct, days: Math.round((last - threshold) / (1000 * 60 * 60 * 24)) } : null;
    }

    // ------------------------------------------------------------------
    //   Section: Collaboration Network
    // ------------------------------------------------------------------
    function buildNetwork(contributors, commits) {
        if (contributors.length < 2) return '';

        const edges = [];
        const byAuthor = {};
        const fileAuthorSets = {};
        commits.forEach(c => {
            const author = (c.author || '').toLowerCase();
            if (!author) return;
            byAuthor[author] = (byAuthor[author] || 0) + 1;
            const files = c.files || [];
            files.forEach(f => {
                if (!fileAuthorSets[f]) fileAuthorSets[f] = new Set();
                fileAuthorSets[f].add(author);
            });
        });

        Object.values(fileAuthorSets).forEach(authors => {
            const arr = Array.from(authors);
            for (let i = 0; i < arr.length; i++) {
                for (let j = i + 1; j < arr.length; j++) {
                    const key = [arr[i], arr[j]].sort().join('::');
                    edges[key] = (edges[key] || 0) + 1;
                }
            }
        });

        const maxEdge = Math.max(...Object.values(edges), 1);
        const nodes = contributors.map(c => {
            const key = (c.login || c.author || c.name || '').toLowerCase();
            return { name: c.login || c.author || c.name || 'Unknown', weight: byAuthor[key] || c.contributions || 1, key };
        }).sort((a, b) => b.weight - a.weight);

        const edgeList = Object.entries(edges).filter(([, w]) => w > 0).sort((a, b) => b[1] - a[1]).slice(0, 15);

        const maxW = Math.max(...nodes.map(n => n.weight), 1);
        const center = nodes[0];

        const isolated = nodes.filter(n => {
            const k = n.key;
            return !edgeList.some(([key]) => key.includes(k));
        });

        const orbitHtml = nodes.map((n, i) => {
            const size = 20 + (n.weight / maxW) * 40;
            const angle = (i / nodes.length) * 360;
            const r = 60 + (n.weight / maxW) * 30;
            const isCenter = i === 0;
            if (isCenter) return '';
            const rad = angle * Math.PI / 180;
            const x = 150 + r * Math.cos(rad);
            const y = 100 + r * Math.sin(rad);
            return `<div class="network-node" style="left:${x - size / 2}px;top:${y - size / 2}px;width:${size}px;height:${size}px;background:#6366f1;font-size:${Math.max(8, size * 0.32)}px" title="${esc(n.name)} (${n.weight} commits)">${esc(n.name[0] || '?').toUpperCase()}</div>`;
        }).join('');

        const centerSize = 30 + (center.weight / maxW) * 40;
        const centerNode = `<div class="network-node network-center" style="left:${150 - centerSize / 2}px;top:${100 - centerSize / 2}px;width:${centerSize}px;height:${centerSize}px;font-size:${Math.max(10, centerSize * 0.32)}px" title="${esc(center.name)} (${center.weight} commits)">${esc(center.name[0] || '?').toUpperCase()}</div>`;

        const isolatedMsg = isolated.length > 1
            ? `<div class="warning-strip">! ${isolated.length - 1} contributor${isolated.length > 2 ? 's' : ''} isolated \u2014 connected only through ${esc(center.name)}</div>`
            : '';

        return '<article class="panel"><div class="panel-header"><h2>Collaboration network</h2></div>' +
            isolatedMsg +
            '<div class="network-canvas" style="height:220px;position:relative">' + centerNode + orbitHtml + '</div>' +
            '<div class="network-legend"><span class="legend-dot" style="background:#6366f1"></span> Contributors <span class="legend-sep">|</span> Larger node = more commits</div></article>';
    }

    // ------------------------------------------------------------------
    //   Section: Code Review Participation
    // ------------------------------------------------------------------
    function buildReviewSection(prs, contributors, isSolo) {
        if (!prs.length) {
            return isSolo
                ? '<article class="panel"><div class="panel-header"><h2>Code review participation</h2></div><p class="collab-note">No pull request data \u2014 solo project or direct-push workflow used.</p></article>'
                : '<article class="panel"><div class="panel-header"><h2>Code review participation</h2></div><p class="collab-note">No pull requests found \u2014 team may use direct-push workflow.</p></article>';
        }

        const reviewerCounts = {};
        const authorCounts = {};
        const reviewComments = {};
        let totalReviewed = 0;

        prs.forEach(p => {
            const author = (p.author || '').toLowerCase();
            if (author) authorCounts[author] = (authorCounts[author] || 0) + 1;
            const reviewer = (p.reviewer || '').toLowerCase();
            if (reviewer) {
                reviewerCounts[reviewer] = (reviewerCounts[reviewer] || 0) + 1;
                totalReviewed++;
            }
            const comments = p.comments || p.review_comments || 0;
            if (reviewer) reviewComments[reviewer] = (reviewComments[reviewer] || 0) + comments;
        });

        const allNames = new Set([...Object.keys(authorCounts), ...Object.keys(reviewerCounts), ...contributors.map(c => (c.login || c.author || c.name || '').toLowerCase()).filter(Boolean)]);
        const reviewRate = prs.length > 0 ? Math.round(totalReviewed / prs.length * 100) : 0;

        const tableRows = Array.from(allNames).filter(Boolean).map(name => {
            const authored = authorCounts[name] || 0;
            const reviewed = reviewerCounts[name] || 0;
            const comments = reviewComments[name] || 0;
            const commentsPerReview = reviewed > 0 ? (comments / reviewed).toFixed(1) : '\u2014';
            const shallow = reviewed > 0 && comments / reviewed < 1;
            return `<div class="review-row">
                <span class="review-author">${esc(name.charAt(0).toUpperCase() + name.slice(1))}</span>
                <span>${authored}</span>
                <span>${reviewed}</span>
                <span class="${shallow ? 'review-shallow' : ''}">${commentsPerReview}${shallow ? ' &#9888;' : ''}</span>
            </div>`;
        }).join('');

        const reviewWarning = reviewRate < 60
            ? `<div class="warning-strip">! Review rate ${reviewRate}% \u2014 ${prs.length - totalReviewed} PRs merged without review</div>`
            : '';

        return '<article class="panel"><div class="panel-header"><h2>Code review participation</h2><span class="badge-muted">' + reviewRate + '% review rate</span></div>' +
            reviewWarning +
            '<div class="review-grid"><div class="review-header"><span>Contributor</span><span>Authored</span><span>Reviewed</span><span>Comments/PR</span></div>' + tableRows + '</div></article>';
    }

    // ------------------------------------------------------------------
    //   Section: Collaboration Health Score
    // ------------------------------------------------------------------
    function buildHealthScore(contributors, commits, prs, collabTable, isSolo) {
        const totalContribs = contributors.reduce((s, c) => s + (c.contributions || 0), 0) || 1;
        const gini = computeGini(contributors.map(c => c.contributions || 0));

        const balanceScore = Math.round((1 - Math.min(1, gini * 2.5)) * 100);
        const prReviewRate = prs.length > 0 ? Math.round(prs.filter(p => (p.reviewer || p.reviewers || '').length > 0).length / prs.length * 100) : (isSolo ? 100 : 0);
        const reviewScore = isSolo ? 100 : Math.round(prReviewRate * 0.6 + 40);
        const maxContribPct = contributors.length > 0 ? Math.max(...contributors.map(c => (c.contributions || 0))) / totalContribs : 0;
        const busFactorScore = Math.round((1 - Math.min(1, maxContribPct * 1.5)) * 100);
        const overlapScore = computeOverlapScore(commits, contributors);
        const consistencyScore = computeConsistencyScore(commits);

        const factors = [
            { label: 'Balance', score: balanceScore, desc: balanceScore > 70 ? 'Good' : balanceScore > 40 ? 'Needs review' : 'Uneven' },
            { label: 'Reviews', score: reviewScore, desc: reviewScore > 70 ? 'Good' : reviewScore > 40 ? 'Needs' : 'Low' },
            { label: 'Overlap', score: overlapScore, desc: overlapScore > 70 ? 'Great' : overlapScore > 40 ? 'Moderate' : 'Siloed' },
            { label: 'Consistency', score: consistencyScore, desc: consistencyScore > 70 ? 'Steady' : consistencyScore > 40 ? 'Bursty' : 'Last-minute' },
            { label: 'Bus factor', score: busFactorScore, desc: busFactorScore > 70 ? 'Distributed' : busFactorScore > 40 ? 'Concentrated' : 'Single-owner' },
        ];

        const total = factors.reduce((s, f) => s + f.score, 0);
        const health = Math.round(total / factors.length);

        const barHtml = factors.map(f => {
            const fillClass = f.score >= 70 ? 'fill-success' : f.score >= 45 ? 'fill-warning' : 'fill-danger';
            const textClass = f.score >= 70 ? 'text-success' : f.score >= 45 ? 'text-warning' : 'text-danger';
            return `<div class="health-factor">
                <span class="health-factor-label">${f.label}</span>
                <div class="health-factor-track"><div class="health-factor-fill ${fillClass}" style="width:${f.score}%"></div></div>
                <span class="health-factor-score ${textClass}">${f.score}</span>
                <span class="health-factor-desc">${f.desc}</span>
            </div>`;
        }).join('');

        const badgeClass = health >= 70 ? 'health-badge-good' : health >= 45 ? 'health-badge-warning' : 'health-badge-danger';
        return '<article class="panel"><div class="panel-header"><h2>Teamwork signals</h2><span class="health-total-badge ' + badgeClass + '">' + health + '/100</span></div>' +
            '<p class="collab-note">An average of five signals from the Git history, each out of 100. It is not part of the rubric mark.</p>' +
            '<div class="health-factors">' + barHtml + '</div></article>';
    }

    function computeOverlapScore(commits, contributors) {
        if (!commits.length || contributors.length < 2) return 100;
        const byDay = {};
        commits.filter(c => c.date).forEach(c => {
            const d = new Date(c.date).toDateString();
            if (!byDay[d]) byDay[d] = new Set();
            byDay[d].add((c.author || '').toLowerCase());
        });
        const days = Object.values(byDay);
        const multiAuthorDays = days.filter(s => s.size >= 2).length;
        return days.length > 0 ? Math.round(multiAuthorDays / days.length * 100) : 50;
    }

    function computeConsistencyScore(commits) {
        const dated = commits.filter(c => c.date).map(c => new Date(c.date));
        if (dated.length < 3) return 100;
        const sorted = dated.sort((a, b) => a - b);
        const span = (sorted[sorted.length - 1] - sorted[0]) / (1000 * 60 * 60 * 24);
        if (span < 2) return 30;
        const perDay = sorted.length / (span + 1);
        const lastThird = new Date(sorted[sorted.length - 1].getTime() - span / 3 * 24 * 60 * 60 * 1000);
        const lastThirdCount = sorted.filter(d => d >= lastThird).length;
        const lastThirdRatio = lastThirdCount / sorted.length;
        const penalty = Math.max(0, (lastThirdRatio - 0.4) * 100);
        const consistency = Math.round(Math.min(100, Math.max(0, 90 - penalty)));
        return consistency;
    }

    // ------------------------------------------------------------------
    //   Overview: the AI's assessment in plain terms
    // ------------------------------------------------------------------

    function assessmentCard(cr, kind) {
        const pct = cr.max_score > 0 ? Number(cr.score) / Number(cr.max_score) * 100 : 0;
        return `<div class="ai-${kind}-card">
            <div class="ai-${kind}-head"><span class="ai-${kind}-dim">${esc(categoryLabel(cr.category_code))}</span><span class="ai-${kind}-criterion">${esc(criterionLabel(cr))}</span></div>
            <div class="ai-${kind}-score"><span>${Number(cr.score).toFixed(1)}/${Number(cr.max_score || 0).toFixed(0)}</span><span class="ai-${kind}-pct">${pct.toFixed(0)}%</span></div>
            ${cr.remarks ? `<p class="ai-${kind}-remark">${esc(cr.remarks)}</p>` : ''}
        </div>`;
    }

    function renderOverviewTab(r, ev, er, criteria) {
        const container = document.getElementById('overviewContent');
        if (!container) return;
        if (!criteria || !criteria.length) {
            container.innerHTML = empty('No AI assessment',
                r.status === 'Completed' ? 'This repository has no AI evaluation, so there are no strengths or areas for improvement to show.'
                : r.status === 'Evaluating' ? 'The assessment appears here when the evaluation finishes.'
                : 'Evaluate this repository to see the AI’s assessment against the rubric.');
            return;
        }
        const ratio = cr => cr.max_score > 0 ? Number(cr.score) / Number(cr.max_score) : 0;
        const scored = criteria.filter(cr => !isNotScored(cr));
        const strengths = scored.filter(cr => ratio(cr) >= 0.7).sort((a, b) => ratio(b) - ratio(a));
        const concerns = scored.filter(cr => ratio(cr) < 0.5).sort((a, b) => ratio(a) - ratio(b));
        const notScored = criteria.filter(isNotScored);
        const summary = (er && (er.summary || er.overall_remarks)) || '';
        let html = '';
        if (summary) html += `<article class="ai-section"><div class="ai-section-header"><h2>AI summary</h2></div><p class="ai-summary-text">${esc(summary)}</p></article>`;
        if (notScored.length) {
            html += `<article class="ai-section"><div class="ai-section-header"><h2>Not scored by the AI</h2></div>
                <p class="ai-summary-text">These count as 0 until you mark them. They are not a judgement of the student’s work.</p>
                <ul class="not-scored-list">${notScored.map(cr => `<li><strong>${esc(criterionLabel(cr))}</strong><span>${esc(categoryLabel(cr.category_code))} · out of ${Number(cr.max_score || 0).toFixed(0)}</span></li>`).join('')}</ul>
                <button type="button" class="secondary-btn" data-tab="review">Mark in Review</button></article>`;
        }
        html += '<article class="ai-section"><div class="ai-section-header"><h2>Strengths</h2></div>' + (strengths.length
            ? '<div class="ai-card-grid">' + strengths.slice(0, 4).map(cr => assessmentCard(cr, 'strength')).join('') + '</div>'
            : '<p class="ai-empty-section">No criterion scored 70% or more.</p>') + '</article>';
        html += '<article class="ai-section"><div class="ai-section-header"><h2>Areas for improvement</h2></div>' + (concerns.length
            ? '<div class="ai-card-grid">' + concerns.slice(0, 4).map(cr => assessmentCard(cr, 'concern')).join('') + '</div>'
            : '<p class="ai-empty-section success">Every scored criterion reached at least 50%.</p>') + '</article>';
        html += `<p class="ov-nav-hint"><button type="button" class="ov-nav-link" data-tab="evaluation">See every criterion with its evidence in Scores →</button></p>
            <p class="ai-report-footer">This assessment was written by the AI from the repository’s contents. Check flagged criteria in Review before using the mark.</p>`;
        container.innerHTML = html;
    }

    // ------------------------------------------------------------------
    //   Page header and data
    // ------------------------------------------------------------------

    function renderHeader() {
        const r = repository;
        const session = r.session || {};
        const repoName = String(r.repo_url || '').replace(/^https?:\/\/(www\.)?github\.com\//i, '').replace(/\.git$/i, '').replace(/\/$/, '');
        document.title = r.roll_number + ' · ' + (session.name || 'Repository');
        document.getElementById('sessionBack').href = '/sessions/' + sid;
        document.getElementById('sessionBack').textContent = session.name || 'Session';
        document.getElementById('crumbRoll').textContent = r.roll_number;
        document.getElementById('repositoryTitle').textContent = r.roll_number;
        document.getElementById('repositoryUrl').innerHTML = `<a href="${esc(r.repo_url)}" target="_blank" rel="noopener">${esc(repoName)}<span class="sr-only"> (opens GitHub in a new tab)</span> ↗</a>`;
        const status = repositoryStatusLabel();
        const badge = document.getElementById('repositoryStatus');
        badge.textContent = status;
        badge.className = 'status-badge ' + window.statusTone(status);

        const nb = r.neighbours || {};
        const link = (n, dir) => n
            ? `<a class="neighbour-link" href="/sessions/${sid}/repositories/${n.id}${n.needs_review ? '?tab=review' : ''}" rel="${dir === 'previous' ? 'prev' : 'next'}">${dir === 'previous' ? '← ' : ''}${esc(n.roll_number)}${dir === 'next' ? ' →' : ''}</a>`
            : '';
        document.getElementById('neighbourNav').innerHTML = link(nb.previous, 'previous') + link(nb.next, 'next');

        const running = r.status === 'Evaluating';
        const done = r.status === 'Completed';
        document.getElementById('repositoryActions').innerHTML =
            '<div class="dropdown"><button type="button" class="secondary-btn" id="repositoryActionsButton" aria-haspopup="true" aria-expanded="false" aria-controls="repositoryActionsMenu">Actions <span aria-hidden="true">▾</span></button>' +
            '<div class="dropdown-menu" id="repositoryActionsMenu">' +
            (done && r.evaluation_result ? '<a href="/sessions/' + sid + '/repositories/' + rid + '/report">Download report</a>' : '') +
            (running ? '' : '<button type="button" data-run="' + (done && r.evaluation_result ? 'reevaluate' : 'evaluate') + '">' + (done && r.evaluation_result ? 'Re-evaluate…' : 'Evaluate now') + '</button>') +
            '</div></div>';

        const progressPanel = document.getElementById('evalProgress');
        progressPanel.hidden = !running;
        if (running) {
            const pct = Number(r.progress_pct) || 0;
            document.getElementById('evalProgressLabel').textContent = (r.current_step || 'Evaluating') + ' · ' + pct + '%';
            document.getElementById('evalProgressBar').style.width = pct + '%';
        }
    }

    function render(d) {
        repository = d.repository;
        const r = repository;
        const ev = r.evaluation_result || {};
        const er = ev.feedback || ((r.evaluation_data || {}).evaluation || {}).final || {};
        document.getElementById('repositoryError').hidden = true;
        renderHeader();
        renderGradingBanner();
        renderGradeSummary();
        renderOverviewTab(r, ev, er, ev.criterion_results || []);
        renderEvaluationDetailTab(r.evaluation_result);
        renderIngestionTab(r.ingestion);
        renderCollaborationTab();
    }

    async function load() {
        try {
            const response = await fetch('/api/sessions/' + sid + '/repositories/' + rid);
            const d = await response.json().catch(() => ({}));
            if (!response.ok) throw Error(d.error || 'This repository could not be loaded.');
            render(d);
            if (repository.status === 'Evaluating') pollUntilDone();
        } catch (e) {
            const box = document.getElementById('repositoryError');
            box.hidden = false;
            box.textContent = e.message + ' Refresh the page to try again.';
        }
    }

    async function runEvaluation(again) {
        const overrides = (repository.overrides || []).length;
        const message = again
            ? 'Re-evaluate ' + repository.roll_number + '? The AI scores are replaced' + (overrides ? ', and ' + plural(overrides, 'score') + ' you reviewed will be discarded' : '') + '. This can’t be undone.'
            : 'Evaluate ' + repository.roll_number + ' against the session’s rubric?';
        if (!await confirmAction(message, again ? 'Re-evaluate repository' : 'Evaluate repository')) return;
        const response = await fetch('/api/sessions/' + sid + '/repositories/' + rid + '/' + (again ? 'reevaluate' : 'evaluate'), { method: 'POST' }).catch(() => null);
        if (!response || !response.ok) {
            const d = response ? await response.json().catch(() => ({})) : {};
            toast(esc(d.error || 'The evaluation could not start. Check the server is running.'), 'error');
            return;
        }
        toast('Evaluation started');
        repository.status = 'Evaluating';
        renderHeader();
        pollUntilDone();
    }

    function pollUntilDone() {
        if (window._evalPoll) clearInterval(window._evalPoll);
        window._evalPoll = setInterval(async function() {
            try {
                const d = await (await fetch('/api/sessions/' + sid + '/repositories/' + rid)).json();
                const status = d.repository && d.repository.status;
                if (status === 'Evaluating') { repository = d.repository; renderHeader(); return; }
                clearInterval(window._evalPoll);
                window._evalPoll = null;
                if (status === 'Completed') toast('Evaluation finished');
                else if (status === 'Failed') toast('The evaluation failed. See the message at the top of the page.', 'error');
                render(d);
            } catch (e) {
                clearInterval(window._evalPoll);
                window._evalPoll = null;
            }
        }, 3000);
    }

    // ---- Tabs: ARIA tabs pattern, the open tab kept in the URL (?tab=) ----

    const tabList = document.getElementById('repositoryTabs');
    const TAB_ALIASES = { quality: 'evaluation' };
    function selectTab(name, focus) {
        name = TAB_ALIASES[name] || name;
        const button = tabList.querySelector('[data-tab="' + CSS.escape(name) + '"]');
        if (!button) return;
        tabList.querySelectorAll('[role="tab"]').forEach(t => {
            const on = t === button;
            t.classList.toggle('active', on);
            t.setAttribute('aria-selected', String(on));
            t.tabIndex = on ? 0 : -1;
        });
        document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
        if (focus) button.focus();
        const url = new URL(location.href);
        if (name === 'overview') url.searchParams.delete('tab'); else url.searchParams.set('tab', name);
        history.replaceState(null, '', url);
    }
    tabList.addEventListener('keydown', e => {
        const tabs = [...tabList.querySelectorAll('[role="tab"]')];
        const i = tabs.indexOf(document.activeElement);
        if (i < 0) return;
        const next = e.key === 'ArrowRight' ? (i + 1) % tabs.length : e.key === 'ArrowLeft' ? (i - 1 + tabs.length) % tabs.length
            : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : -1;
        if (next < 0) return;
        e.preventDefault();
        selectTab(tabs[next].dataset.tab, true);
    });

    document.addEventListener('click', e => {
        const tabTrigger = e.target.closest('[data-tab]');
        if (tabTrigger && !tabTrigger.closest('#reviewPanel')) {
            selectTab(tabTrigger.dataset.tab, false);
            if (!tabTrigger.closest('#repositoryTabs')) document.getElementById('repositoryTabs').scrollIntoView({ behavior: 'smooth', block: 'start' });
            return;
        }
        const run = e.target.closest('[data-run]');
        if (run) { closeActions(); runEvaluation(run.dataset.run === 'reevaluate'); return; }
        const actions = e.target.closest('#repositoryActionsButton');
        if (actions) {
            const menu = document.getElementById('repositoryActionsMenu');
            const open = !menu.classList.contains('open');
            menu.classList.toggle('open', open);
            actions.setAttribute('aria-expanded', String(open));
            return;
        }
        if (!e.target.closest('#repositoryActionsMenu')) closeActions();
        const category = e.target.closest('.eval-category-header');
        if (category) {
            const open = category.parentElement.classList.toggle('open');
            category.setAttribute('aria-expanded', String(open));
            return;
        }
        const evidence = e.target.closest('.eval-evidence-toggle');
        if (evidence) {
            const body = document.getElementById(evidence.getAttribute('aria-controls'));
            const open = body.classList.toggle('open');
            evidence.classList.toggle('open', open);
            evidence.setAttribute('aria-expanded', String(open));
        }
    });
    function closeActions() {
        const menu = document.getElementById('repositoryActionsMenu');
        if (menu && menu.classList.contains('open')) {
            menu.classList.remove('open');
            document.getElementById('repositoryActionsButton').setAttribute('aria-expanded', 'false');
        }
    }
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeActions(); });
    // The Review tab reports changed scores so the mark and flags above it stay current.
    document.addEventListener('review-changed', () => load());

    // ---- Initialize ----
    selectTab(new URLSearchParams(location.search).get('tab') || 'overview', false);
    load();
});
