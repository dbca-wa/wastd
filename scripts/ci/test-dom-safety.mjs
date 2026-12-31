import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const marker = '" data-test-marker="<b>&"';
function section(path, start, end) {
    const source = readFileSync(path, 'utf8');
    const first = source.indexOf(start);
    const last = source.indexOf(end, first + start.length);
    assert.ok(first >= 0 && last > first, `Missing source section: ${path}`);
    return source.slice(first, last);
}
function loadFunction(path, start, end, name, context) {
    const sandbox = vm.createContext(context);
    vm.runInContext(section(path, start, end), sandbox);
    return vm.runInContext(name, sandbox);
}

// These focused DOM doubles reject dynamic markup and record property/text writes.
// They do not replace browser, Django integration or CodeQL checks.
function node() {
    return {
        children: [],
        attributes: {},
        append(...items) {
            for (const item of items) {
                if (typeof item === 'string') assert.ok(!item.includes('data-test-marker'));
                this.children.push(item);
            }
            return this;
        },
        appendChild(item) { this.append(item); },
        empty() { this.children = []; return this; },
        text(value) { this.textContent = String(value); return this; },
        attr(attrs) { Object.assign(this.attributes, attrs); return this; },
        show() { this.visible = true; return this; },
        hide() { this.visible = false; return this; },
    };
}

test('sample renderer keeps existing label, comment and option values as literal data', () => {
    const fields = { tissue_type: node(), sample_label: node(), comments: node() };
    const row = { dataset: {}, querySelector: selector => fields[selector.match(/"([^"]+)"/)[1]] };
    const document = {
        getElementById: () => ({
            textContent: JSON.stringify([{ tissue_type: 'SKIN', description: 'Skin' },
                { tissue_type: 'X' + marker, description: marker }]),
        }),
        createElement(tag) {
            if (tag === 'option') return node();
            assert.equal(tag, 'template');
            return {
                set innerHTML(markup) { assert.ok(!markup.includes('data-test-marker')); },
                content: { firstElementChild: row },
            };
        },
    };
    const render = loadFunction('wamtram2/static/js/observation_management.js',
        'function createSampleElement(', 'function saveOriginalFormData(',
        'createSampleElement', { document });
    assert.equal(render({ sample_id: 12, tissue_type: 'SKIN', sample_label: 'A-1', comments: 'normal' }), row);
    assert.equal(fields.sample_label.value, 'A-1');
    assert.equal(fields.comments.value, 'normal');
    assert.equal(fields.tissue_type.children[0].selected, true);
    fields.tissue_type.empty();
    render({ sample_id: marker, tissue_type: 'X' + marker, sample_label: marker, comments: '<i>literal</i>' });
    assert.equal(row.dataset.sampleId, marker);
    assert.equal(fields.sample_label.value, marker);
    assert.equal(fields.comments.value, '<i>literal</i>');
    assert.equal(fields.tissue_type.children[1].textContent, marker);
    assert.equal(fields.tissue_type.children[1].selected, true);
    fields.tissue_type.empty();
    render();
    assert.equal(fields.sample_label.value, '');
    assert.equal(fields.comments.value, '');
});

test('batch preview displays synthetic place codes as text, preserving dates and rows', () => {
    const preview = node();
    const sectionNode = node();
    const values = { '#location': 'LOC', '#place': 'PLACE', '#year': '2026',
        '#nightStart': '1', '#nightEnd': '2', '#startDate': '2026-12-30' };
    const $ = key => {
        if (key === '#previewContent') return preview;
        if (key === '#previewSection') return sectionNode;
        if (key.startsWith('<')) {
            assert.ok(!key.includes('data-test-marker'));
            return node();
        }
        return { val: () => values[key] };
    };
    const render = loadFunction('wamtram2/templates/wamtram2/batch_create_batches.html',
        'function updatePreview(', '// Update preview when form fields change',
        'updatePreview', { $ });
    render();
    const row = () => preview.children[0].children[1].children[0].children.map(item => item.textContent);
    assert.deepEqual(row(), ['1', 'N1PLACE26', '2026-12-30']);
    values['#place'] = marker;
    render();
    assert.deepEqual(row(), ['1', 'N1' + marker + '26', '2026-12-30']);
    assert.equal(preview.children[0].children[1].children.length, 2);
    values['#location'] = '';
    render();
    assert.equal(sectionNode.visible, false);
});

test('attachment form preserves formset field names and rejects malformed index', () => {
    let index = '2';
    const forms = node();
    const title = node();
    const file = node();
    const $ = key => {
        if (key === '#id_uploaded_file_set-TOTAL_FORMS') {
            return { val: value => value === undefined ? index : (index = String(value)) };
        }
        if (key === '#file-upload-forms') return forms;
        assert.ok(key.startsWith('\n') || key.startsWith('<'));
        assert.ok(!key.includes('data-test-marker'));
        return { find: selector => selector.includes('text') ? title : file };
    };
    const add = loadFunction('marine_mammal_incidents/templates/marine_mammal_incidents/incident_form.html',
        'function addFileForm(', '$(document).ready(function()',
        'addFileForm', { $ });
    add();
    assert.equal(title.attributes.name, 'uploaded_file_set-2-title');
    assert.equal(file.attributes.id, 'id_uploaded_file_set-2-file');
    assert.equal(index, '3');
    assert.equal(forms.children.length, 1);
    index = marker;
    add();
    assert.equal(forms.children.length, 1);
    assert.equal(index, marker);
});

test('delete posts only to same origin and assigns CSRF token as a property', () => {
    const template = 'wamtram2/templates/wamtram2/trtentrybatch_detail.html';
    const callbackCode = section(template, "confirmEntryDeleteButton.addEventListener('click', function() {",
        '// Delete batch confirmation modal logic');
    const run = (deleteUrl, csrfValue) => {
        const body = node();
        let submitted = false;
        const document = {
            body, querySelector: () => ({ value: csrfValue }),
            createElement: tag => {
                const elem = node();
                if (tag === 'form') elem.submit = () => { submitted = true; };
                return elem;
            },
        };
        vm.runInNewContext(callbackCode, {
            confirmEntryDeleteButton: { addEventListener: (_event, fn) => fn() },
            deleteUrl, document, showLoadingSpinner() {},
            URL, window: { location: { href: 'https://example.invalid/batch/', origin: 'https://example.invalid', protocol: 'https:' } },
        });
        return { body, submitted };
    };
    const result = run('/delete/12/', marker);
    assert.equal(result.submitted, true);
    const form = result.body.children[0];
    assert.equal(form.action, 'https://example.invalid/delete/12/');
    assert.equal(form.children[0].value, marker);
    assert.equal(form.children[0].name, 'csrfmiddlewaretoken');
    for (const target of ['https://other.invalid/delete/', 'javascript:void(0)', '']) {
        assert.equal(run(target, 'normal-token').submitted, false);
    }
});
