// Shared rubric editor for "Write a new rubric" and "Edit". Instructors type names and points only:
// the internal criterion keys and group codes are made for them, and existing keys are kept so past marks still match.
(function () {
    function slug(text) {
        return String(text || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 48) || 'criterion';
    }

    function criterionRow(x) {
        var row = document.createElement('div');
        row.className = 'criterion-builder-row';
        if (x && x.key) row.dataset.key = x.key;
        var described = !!(x && x.description);
        row.innerHTML =
            '<div class="criterion-line">' +
            '<label class="field grow"><span>Criterion</span><input class="criterion-name-input" required placeholder="e.g. README" value="' + esc(window.plainName((x && x.name) || '')) + '"></label>' +
            '<label class="field points"><span>Points</span><input class="criterion-score-input" type="number" min="0.5" step="0.5" required value="' + ((x && x.max_score) != null ? Number(x.max_score) : 5) + '"></label>' +
            '<button type="button" class="icon-btn remove-criterion" aria-label="Remove this criterion"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>' +
            '</div>' +
            '<label class="field"><span>What should the AI check?</span>' +
            '<textarea class="criterion-desc-input" rows="2" required minlength="15" placeholder="What does a good submission show? Name the files, behaviour or evidence the AI should look for.">' + esc((x && x.description) || '') + '</textarea>' +
            (x && x.key && !described ? '<small class="field-hint is-warn">Needed: until you describe it, the AI guesses from the name.</small>' : '') +
            '</label>';
        return row;
    }

    function groupCard(c) {
        var card = document.createElement('article');
        card.className = 'panel rubric-builder';
        if (c && c.code) card.dataset.code = c.code;
        card.innerHTML =
            '<div class="rubric-builder-head"><label class="field grow"><span>Group name</span><input class="category-name-input" required placeholder="e.g. Code quality" value="' + esc(window.plainName((c && c.name) || '')) + '"></label>' +
            '<span class="group-total" aria-live="polite"></span>' +
            '<button type="button" class="secondary-btn remove-group">Remove group</button></div>' +
            '<div class="builder-criteria"></div>' +
            '<button type="button" class="table-btn add-criterion">Add a criterion</button>';
        var list = card.querySelector('.builder-criteria');
        ((c && c.criteria && c.criteria.length) ? c.criteria : [null]).forEach(function (x) { list.appendChild(criterionRow(x)); });
        return card;
    }

    window.RubricEditor = function (host, totalEl, categories) {
        function total() {
            var sum = 0;
            host.querySelectorAll('.rubric-builder').forEach(function (card) {
                var g = 0;
                card.querySelectorAll('.criterion-score-input').forEach(function (i) { g += Number(i.value) || 0; });
                card.querySelector('.group-total').textContent = g + ' points';
                sum += g;
            });
            if (totalEl) totalEl.textContent = sum ? sum + ' points in total. A student’s points are scaled to a mark out of 20.' : 'Add criteria and points.';
        }
        function addGroup(c) { host.appendChild(groupCard(c)); total(); }
        (categories && categories.length ? categories : [null]).forEach(addGroup);
        host.addEventListener('input', total);
        host.addEventListener('click', function (e) {
            var t = e.target;
            if (t.closest('.add-criterion')) {
                var list = t.closest('.rubric-builder').querySelector('.builder-criteria');
                list.appendChild(criterionRow(null));
                list.lastElementChild.querySelector('input').focus();
            } else if (t.closest('.remove-criterion')) {
                var rows = t.closest('.builder-criteria');
                if (rows.children.length > 1) t.closest('.criterion-builder-row').remove();
                else toast('A group needs at least one criterion. Remove the group instead.', 'error');
            } else if (t.closest('.remove-group')) {
                if (host.children.length > 1) t.closest('.rubric-builder').remove();
                else toast('A rubric needs at least one group.', 'error');
            } else return;
            total();
        });
        return {
            addGroup: function () { addGroup(null); host.lastElementChild.querySelector('input').focus(); },
            collect: function () {
                var used = {};
                host.querySelectorAll('.criterion-builder-row[data-key]').forEach(function (r) { used[r.dataset.key] = true; });
                return Array.prototype.map.call(host.querySelectorAll('.rubric-builder'), function (card, ci) {
                    return {
                        code: card.dataset.code || 'C' + (ci + 1),
                        name: card.querySelector('.category-name-input').value.trim(),
                        criteria: Array.prototype.map.call(card.querySelectorAll('.criterion-builder-row'), function (row) {
                            var name = row.querySelector('.criterion-name-input').value.trim();
                            var key = row.dataset.key;
                            if (!key) { key = slug(name); var base = key, n = 2; while (used[key]) key = base + '_' + n++; }
                            used[key] = true;
                            return { key: key, name: name, description: row.querySelector('.criterion-desc-input').value.trim(),
                                     max_score: Number(row.querySelector('.criterion-score-input').value) };
                        })
                    };
                });
            }
        };
    };
})();
