import { execFile, execFileSync } from 'node:child_process';
import { readFileSync, mkdtempSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { promisify } from 'node:util';

// Real Chrome, real DOM and jQuery, synthetic fixtures. No live application/API.
// When running on a PR, compare normal behaviour against the exact base commit.
const baseline = process.env.BASE_SHA;
const jquery = readFileSync(process.argv[2], 'utf8');
const paths = {
    sample: 'wamtram2/static/js/observation_management.js',
    preview: 'wamtram2/templates/wamtram2/batch_create_batches.html',
    deletion: 'wamtram2/templates/wamtram2/trtentrybatch_detail.html',
    attachment: 'marine_mammal_incidents/templates/marine_mammal_incidents/incident_form.html',
};
function section(source, start, end) {
    const a = source.indexOf(start), b = source.indexOf(end, a + start.length);
    if (a < 0 || b <= a) throw new Error(`Missing section: ${start}`);
    return source.slice(a, b);
}
function page(ref) {
    const read = path => ref ? execFileSync('git', ['show', `${ref}:${path}`], { encoding: 'utf8' }) : readFileSync(path, 'utf8');
    const sample = read(paths.sample), preview = read(paths.preview), deletion = read(paths.deletion), attachment = read(paths.attachment);
    const code = [
        section(sample, 'function setSamples()', 'function saveOriginalFormData('),
        section(sample, 'let deletedSamples = new Set()', '// Add global variable to track deleted measurements'),
        section(preview, 'function updatePreview(', '// Form submission'),
        section(deletion, '// Entry delete confirmation modal logic', '// Delete batch confirmation modal logic'),
        section(attachment, 'function addFileForm(', '$(document).ready(function()'),
        section(attachment, "$('#add-more-files').click(addFileForm);", '// Form submission handler'),
    ].join('\n');
    return `<!doctype html><meta charset="utf-8"><title>WAStD synthetic browser regression</title>
    <script src="/jquery.js"></script>
    <div id="sampleContainer"></div><script type="application/json" id="tissue-types-data">[{"tissue_type":"SKIN","description":"Skin"},{"tissue_type":"BLOOD","description":"Blood"}]</script>
    <input name="csrfmiddlewaretoken" value="test-token">
    <input id="location" value="LOC"><input id="place" value="PLACE"><input id="year" value="2026"><input id="nightStart" value="1"><input id="nightEnd" value="2"><input id="startDate" value="2026-12-30">
    <div id="previewSection" style="display:none"><div id="previewContent"></div></div>
    <button class="delete-entry-btn" data-entry-id="12" data-url="/delete/12/">Delete entry</button><span id="entryIdToDelete"></span><span id="entryIdToDeleteText"></span><input id="entryDeleteConfirmationInput"><button id="confirmEntryDeleteButton" disabled>Confirm</button>
    <form id="incidentForm"><input name="uploaded_file_set-TOTAL_FORMS" id="id_uploaded_file_set-TOTAL_FORMS" value="0"><div id="file-upload-forms"></div><button type="button" id="add-more-files">Add</button></form>
    <pre id="result">NOT RUN</pre>
    <script>
    const initialData = {basic_info:{observation_id:12,turtle_id:34},samples:[{sample_id:1,tissue_type:'BLOOD',sample_label:'S-1',comments:'Existing'},{sample_id:2,tissue_type:'SKIN',sample_label:'S-2',comments:'Remove'}]};
    let request, submitted, alertMessage;
    window.fetch = async (url, options) => {request={url, options}; return {json:async()=>({status:'error',message:'synthetic response'})};};
    window.alert = message => {alertMessage=message;};
    HTMLFormElement.prototype.submit = function(){submitted={action:this.action,method:this.method,token:new FormData(this).get('csrfmiddlewaretoken')};};
    function showLoadingSpinner(){}
    ${code}
    const q = selector => document.querySelector(selector);
    const eq = (actual, expected, label) => {if(JSON.stringify(actual)!==JSON.stringify(expected)) throw new Error(label+': '+JSON.stringify(actual)+' != '+JSON.stringify(expected));};
    const change = (selector,value) => {q(selector).value=value; q(selector).dispatchEvent(new Event('input',{bubbles:true}));};
    const rows = () => [...document.querySelectorAll('#previewContent tbody tr')].map(row=>[...row.cells].map(cell=>cell.textContent));
    const report = [];
    async function run(){
        setSamples();
        eq(q('.sample-row select').value,'BLOOD','existing sample selection');
        eq(q('.sample-row [name=sample_label]').value,'S-1','existing sample label');
        eq(q('.sample-row [name=comments]').value,'Existing','existing comment');
        const existing=q('.sample-row'); existing.querySelector('[name=comments]').value='Edited';
        deleteSample({target:document.querySelectorAll('.delete-sample')[1]});
        addSample(); const added=document.querySelectorAll('.sample-row')[1];
        added.querySelector('[name=tissue_type]').value='SKIN'; added.querySelector('[name=sample_label]').value='NEW';
        await saveSampleChanges();
        eq(request.url,'/wamtram2/api/samples-update/','sample endpoint'); eq(request.options.method,'POST','sample method');
        eq(JSON.parse(request.options.body),{turtle_id:34,samples:[{sample_id:'1',tissue_type:'BLOOD',sample_label:'S-1',comments:'Edited',observation_id:12},{sample_id:null,tissue_type:'SKIN',sample_label:'NEW',comments:'',observation_id:12}],deletedSamples:['2']},'sample payload');
        report.push('PASS sample existing/add/edit/delete/save payload');
        updatePreview(); eq(rows(),[['1','N1PLACE26','2026-12-30'],['2','N2PLACE26','2026-12-31']],'preview dates');
        change('#place',''); eq(rows()[0],['1','N1LOC26','2026-12-30'],'fallback code');
        change('#startDate',''); eq(rows()[0][2],'-','optional date');
        change('#nightEnd','0'); change('#nightStart','3'); eq(q('#previewSection').style.display,'none','invalid range');
        report.push('PASS batch preview date range, fallback, optional date');
        q('.delete-entry-btn').click(); change('#entryDeleteConfirmationInput','wrong'); eq(q('#confirmEntryDeleteButton').disabled,true,'wrong confirmation');
        change('#entryDeleteConfirmationInput','I confirm to delete entry 12'); q('#confirmEntryDeleteButton').click();
        eq(submitted,{action:location.origin+'/delete/12/',method:'post',token:'test-token'},'delete POST payload');
        report.push('PASS deletion confirmation and same-origin POST');
        q('#add-more-files').click(); q('#add-more-files').click();
        eq(q('#id_uploaded_file_set-TOTAL_FORMS').value,'2','attachment count');
        const title=q('#id_uploaded_file_set-0-title'), file=q('#id_uploaded_file_set-0-file'); title.value='Synthetic file';
        const transfer=new DataTransfer(); transfer.items.add(new File(['synthetic content'],'test.txt',{type:'text/plain'})); file.files=transfer.files;
        document.querySelectorAll('.delete-file')[1].click();
        const formData=new FormData(q('#incidentForm')); eq(formData.get('uploaded_file_set-0-title'),'Synthetic file','attachment title');
        eq(formData.get('uploaded_file_set-0-file').name,'test.txt','attachment file'); eq(document.querySelectorAll('.file-form').length,1,'attachment removal');
        report.push('PASS attachment add/select/remove/form payload');
        if (${!ref}) {
            const marker='" data-fixture-probe="<b>&';
            initialData.samples=[{sample_id:3,tissue_type:'SKIN',sample_label:marker,comments:'<i>literal</i>'}]; setSamples();
            eq(q('.sample-row [name=sample_label]').value,marker,'literal label'); eq(q('.sample-row [name=comments]').value,'<i>literal</i>','literal comment');
            eq(q('[data-fixture-probe]'),null,'no injected attribute'); change('#nightStart','1'); change('#nightEnd','2'); change('#place','<b>literal</b>');
            eq(rows()[0][1],'N1<b>literal</b>26','literal batch code'); eq(q('#previewContent td b'),null,'no injected tags');
            submitted=null; q('.delete-entry-btn').dataset.url='https://example.invalid/delete/'; q('.delete-entry-btn').click(); q('#confirmEntryDeleteButton').click(); eq(submitted,null,'reject external delete URL');
            change('#id_uploaded_file_set-TOTAL_FORMS','invalid'); q('#add-more-files').click(); eq(document.querySelectorAll('.file-form').length,1,'reject malformed index');
            report.push('PASS hardening: literal text, external URL, invalid form index');
        }
        q('#result').textContent=report.join('\\n')+'\\nALL PASSED';
    }
    run().catch(error=>{q('#result').textContent=report.join('\\n')+'\\nFAIL '+error.stack;});
    </script>`;
}
for (const ref of [...(baseline ? [baseline] : []), null]) {
    const html = page(ref);
    const server = createServer((req, res) => {
        if (req.url === '/jquery.js') { res.setHeader('Content-Type','application/javascript'); res.end(jquery); }
        else { res.setHeader('Content-Type','text/html; charset=utf-8'); res.end(html); }
    });
    await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});
    const profile = mkdtempSync(join(tmpdir(),'wastd-chrome-'));
    try {
        const {stdout} = await promisify(execFile)(process.env.CHROME_BIN || 'google-chrome', [
            '--headless','--no-first-run','--disable-background-networking',
            // Hosted runners may restrict browser user namespaces. Only local fixtures are served.
            ...(process.env.CI ? ['--no-sandbox'] : []),`--user-data-dir=${profile}`,
            '--virtual-time-budget=5000','--dump-dom',`http://127.0.0.1:${server.address().port}/`,
        ], {timeout:45000,maxBuffer:4*1024*1024});
        const result=stdout.match(/<pre id="result">([\s\S]*?)<\/pre>/)?.[1] || 'Missing test result';
        console.log(`${ref ? 'BASE '+ref : 'CANDIDATE'}:\n${result}`);
        if (!result.endsWith('ALL PASSED')) throw new Error('Browser regression failed');
    } finally {server.close();rmSync(profile,{recursive:true,force:true});}
}
