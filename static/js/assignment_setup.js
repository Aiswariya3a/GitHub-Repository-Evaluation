// Assignment setup fields, shared by "New session" and "Assignment setup" on a session.
// Each answer replaces something the evaluator used to assume (see services/assignment_settings.py).
(function() {
    function pad(n) { return String(n).padStart(2, '0'); }
    function toLocalInput(iso) {
        if (!iso) return '';
        var d = new Date(iso);
        return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + 'T' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    }
    var zone = (Intl.DateTimeFormat().resolvedOptions().timeZone || 'your time zone');

    function html(prefix) {
        var p = prefix;
        return '<fieldset class="setup-group"><legend>Who does the work?</legend>' +
            '<label class="setup-choice"><input type="radio" name="' + p + 'work" value="individual" required><span><b>Individual</b><small>One student per repository. One contributor is expected, not a weakness.</small></span></label>' +
            '<label class="setup-choice"><input type="radio" name="' + p + 'work" value="team"><span><b>Team</b><small>Several students share a repository. Everyone is expected to commit.</small></span></label>' +
            '<div class="setup-inline" data-team-only hidden><label for="' + p + 'TeamSize">Students per team</label><input id="' + p + 'TeamSize" type="number" min="2" max="20" step="1" inputmode="numeric" placeholder="e.g. 3"><small>Optional. Used to spot members who didn’t commit.</small></div>' +
            '</fieldset>' +
            '<fieldset class="setup-group"><legend>AI tools (ChatGPT, Copilot, Claude…)</legend>' +
            '<label class="setup-choice"><input type="radio" name="' + p + 'ai" value="not_allowed" required><span><b>Not allowed</b><small>Signs of AI tools are flagged for your review. Scores are never changed for it.</small></span></label>' +
            '<label class="setup-choice"><input type="radio" name="' + p + 'ai" value="disclose"><span><b>Allowed if disclosed</b><small>Repositories without an AI-use note (a file or a README section) are flagged.</small></span></label>' +
            '<label class="setup-choice"><input type="radio" name="' + p + 'ai" value="allowed"><span><b>Allowed</b><small>The result and the student’s understanding are scored; AI use isn’t checked.</small></span></label>' +
            '</fieldset>' +
            '<label class="setup-check"><input type="checkbox" id="' + p + 'Workflow"><span><b>Branches and pull requests were expected</b><small>Off: working on one branch is fine; git practice is judged on commit messages and steady progress.</small></span></label>' +
            '<details class="setup-more"><summary>Starter code, deadline and branch</summary>' +
            '<label for="' + p + 'Starter">Starter code repository <span class="muted">optional</span></label>' +
            '<input id="' + p + 'Starter" type="url" placeholder="https://github.com/course/assignment-template">' +
            '<small class="setup-help">If students began from a template, files they didn’t change aren’t credited.</small>' +
            '<label for="' + p + 'Deadline">Deadline <span class="muted">optional</span></label>' +
            '<input id="' + p + 'Deadline" type="datetime-local">' +
            '<small class="setup-help">The last commit before this time is evaluated; later commits are listed as late. Time zone: ' + window.esc(zone) + '.</small>' +
            '<label for="' + p + 'Branch">Branch <span class="muted">optional</span></label>' +
            '<input id="' + p + 'Branch" placeholder="Default branch" autocomplete="off" spellcheck="false">' +
            '<small class="setup-help">Leave empty to evaluate each repository’s default branch.</small>' +
            '</details>';
    }

    function mount(host, prefix, settings) {
        host.innerHTML = html(prefix);
        var touched = false;
        var workflow = host.querySelector('#' + prefix + 'Workflow');
        workflow.addEventListener('change', function() { touched = true; });
        host.addEventListener('change', function(e) {
            if (e.target.name !== prefix + 'work') return;
            var team = e.target.value === 'team';
            host.querySelector('[data-team-only]').hidden = !team;
            if (!touched) workflow.checked = team;  // teams usually work through PRs; individuals usually don't
        });
        if (settings) fill(host, prefix, settings);
        return {
            read: function() { return read(host, prefix); },
            fill: function(s) { touched = true; fill(host, prefix, s); },
        };
    }

    function fill(host, prefix, s) {
        s = s || {};
        var w = host.querySelector('input[name="' + prefix + 'work"][value="' + s.work_mode + '"]');
        if (w) { w.checked = true; host.querySelector('[data-team-only]').hidden = s.work_mode !== 'team'; }
        var a = host.querySelector('input[name="' + prefix + 'ai"][value="' + s.ai_policy + '"]');
        if (a) a.checked = true;
        host.querySelector('#' + prefix + 'TeamSize').value = s.team_size || '';
        host.querySelector('#' + prefix + 'Workflow').checked = !!s.git_workflow;
        host.querySelector('#' + prefix + 'Starter').value = s.starter_repo_url || '';
        host.querySelector('#' + prefix + 'Deadline').value = toLocalInput(s.deadline);
        host.querySelector('#' + prefix + 'Branch').value = s.branch || '';
        if (s.starter_repo_url || s.deadline || s.branch) host.querySelector('.setup-more').open = true;
    }

    function read(host, prefix) {
        var w = host.querySelector('input[name="' + prefix + 'work"]:checked');
        var a = host.querySelector('input[name="' + prefix + 'ai"]:checked');
        var deadline = host.querySelector('#' + prefix + 'Deadline').value;
        return {
            work_mode: w ? w.value : null,
            team_size: host.querySelector('#' + prefix + 'TeamSize').value || null,
            ai_policy: a ? a.value : null,
            git_workflow: host.querySelector('#' + prefix + 'Workflow').checked,
            starter_repo_url: host.querySelector('#' + prefix + 'Starter').value.trim() || null,
            deadline: deadline ? new Date(deadline).toISOString() : null,
            branch: host.querySelector('#' + prefix + 'Branch').value.trim() || null,
        };
    }

    window.AssignmentSetup = { mount: mount };
})();
