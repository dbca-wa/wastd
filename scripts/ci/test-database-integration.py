"""Synthetic database integration tests, executed in the candidate image on isolated CI.

Uses actual Django views/templates, MSSQL ODBC, PostGIS and local file storage.
The WAMTRAM2 legacy schema is represented by the relevant Django model tables;
this is not a copy of the production database or its stored procedures/triggers.
"""
import json
import os
from urllib.parse import urlparse

# Refuse execution against anything except the dedicated CI container aliases.
POSTGIS_ONLY = os.environ.get('UAT_POSTGIS_ONLY') == 'true'
if not POSTGIS_ONLY and (os.environ.get('DB_HOST'), os.environ.get('DB_NAME')) != ('uat-sql', 'wastd_uat'):
    raise RuntimeError('UAT requires the dedicated synthetic SQL Server database')
pg = urlparse(os.environ.get('DATABASE_URL', ''))
if (pg.hostname, pg.path) != ('uat-pg', '/wastd_uat') or os.environ.get('LOCAL_MEDIA_STORAGE') != 'true':
    raise RuntimeError('UAT requires dedicated PostGIS and local media')
os.environ['DJANGO_SETTINGS_MODULE'] = 'wastd.settings'

import django

django.setup()
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections, models
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from marine_mammal_incidents.models import Incident, Species, Uploaded_file
from users.models import Organisation
from wamtram2 import models as w


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def response_ok(response, status=200):
    require(response.status_code == status, f'HTTP {response.status_code}, expected {status}: {response.content[:500]!r}')
    return response


def contains(response, marker):
    response_ok(response)
    require(marker.encode() in response.content, f'Missing rendered marker: {marker}')


def json_post(client, name, data):
    response = client.post(reverse(name), json.dumps(data), content_type='application/json', HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
    response_ok(response)
    return response.json()


def create_model_fixture():
    # Unmanaged model tables have no Django migrations. Include all referenced
    # models, with deferred foreign keys, in the *empty* synthetic database.
    roots = [w.TrtSamples, w.TrtObservations, w.TrtDataEntry, w.TrtEntryBatchOrganisation,
             w.TrtDamage, w.TrtRecordedIdentification, w.TrtRecordedTags, w.TrtRecordedPitTags,
             w.TrtMeasurements, w.TrtTagStates, w.TrtPitTagStates, w.TrtDataEntryPersons]
    ordered = []
    seen = set()
    def visit(model):
        if model in seen:
            return
        require(model._meta.app_label == 'wamtram2', f'Unexpected model: {model}')
        seen.add(model)
        for field in model._meta.local_fields:
            if field.is_relation and field.remote_field:
                visit(field.remote_field.model)
        ordered.append(model)
    for model in roots:
        visit(model)
    sql = connections['wamtram2']
    with sql.cursor() as cursor:
        cursor.execute('SELECT DB_NAME(), CAST(SERVERPROPERTY(\'ProductVersion\') AS varchar(128))')
        database, version = cursor.fetchone()
        require(database == 'wastd_uat', f'Unexpected database: {database}')
        cursor.execute("SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped = 0")
        require(cursor.fetchone()[0] == 0, 'Synthetic SQL Server must be empty')
        print(f'PASS SQL Server connection via configured Django backend (version {version})')
    with sql.schema_editor() as editor:
        for model in ordered:
            editor.create_model(model)
    print(f'Created {len(ordered)} synthetic WAMTRAM2 model tables')


def boolean_fields(model):
    return {f.name: False for f in model._meta.local_fields if isinstance(f, models.BooleanField) and not f.null and not f.has_default()}


def main():
    call_command('migrate', database='default', interactive=False, verbosity=0)
    user = get_user_model().objects.create_superuser(username='uat-user', email='uat@example.invalid', password=None)
    org = Organisation.objects.create(code='uat', label='Synthetic UAT')
    user.organisations.add(org)
    client = Client(enforce_csrf_checks=True, HTTP_HOST='localhost')
    client.force_login(user)
    run_incident(client)
    if not POSTGIS_ONLY:
        run_wamtram(client, org)
    print('ALL SYNTHETIC DATABASE INTEGRATION TESTS PASSED')


def run_wamtram(client, org):
    create_model_fixture()
    location = w.TrtLocations.objects.create(location_code='ZZ', location_name='Synthetic location')
    place = w.TrtPlaces.objects.create(place_code='UAT', place_name='Synthetic place', location_code=location)
    w.TrtYesNo.objects.create(code='Y', description='Yes')
    w.TrtYesNo.objects.create(code='N', description='No')
    species = w.TrtSpecies.objects.create(species_code='ZZ', common_name='Synthetic turtle', hide_dataentry=False)
    turtle = w.TrtTurtles.objects.create(species_code=species, sex='I')
    tissue = w.TrtTissueTypes.objects.create(tissue_type='SKIN', description='Synthetic skin')
    # Seed an existing observation: this UAT covers editing its samples, not
    # legacy observation creation (save() strips database-derived fields).
    w.TrtObservations.objects.bulk_create([w.TrtObservations(
        turtle=turtle, observation_date=timezone.now(), measurements='N',
        date_convention='C', **boolean_fields(w.TrtObservations))])
    obs = w.TrtObservations.objects.get(turtle=turtle)
    keep = w.TrtSamples.objects.create(turtle=turtle, tissue_type=tissue, observation_id=obs.pk, sample_label='UAT existing', comments='Before')
    remove = w.TrtSamples.objects.create(turtle=turtle, tissue_type=tissue, observation_id=obs.pk, sample_label='UAT remove')
    obs_url = reverse('wamtram2:observation_management', args=[obs.pk])
    page = client.get(obs_url)
    for marker in ('sampleContainer', 'tissue-types-data', 'UAT existing', 'Synthetic skin'):
        contains(page, marker)
    payload = {'turtle_id': turtle.pk, 'samples': [
        {'sample_id': keep.pk, 'tissue_type': tissue.pk, 'sample_label': 'UAT edited "&', 'comments': 'Updated <b>text</b>', 'observation_id': obs.pk},
        {'sample_id': None, 'tissue_type': tissue.pk, 'sample_label': 'UAT new', 'comments': 'New', 'observation_id': obs.pk}], 'deletedSamples': [remove.pk]}
    result = json_post(client, 'wamtram2:samples_update', payload)
    require(result['status'] == 'success', result)
    keep.refresh_from_db()
    require(keep.sample_label == 'UAT edited "&' and keep.comments == 'Updated <b>text</b>', 'Edited sample did not persist')
    require(not w.TrtSamples.objects.filter(pk=remove.pk).exists(), 'Deleted sample still present')
    require(w.TrtSamples.objects.filter(observation_id=obs.pk, sample_label='UAT new').exists(), 'New sample missing')
    contains(client.get(obs_url), 'UAT new')
    print('PASS rendered observation page, CSRF POST, SQL Server sample add/edit/delete and reload')

    batch_url = reverse('wamtram2:batch_create_batches')
    for marker in ('previewContent', 'Synthetic location', 'Synthetic place'):
        contains(client.get(batch_url), marker)
    result = json_post(client, 'wamtram2:batch_create_batches', {'location_code': location.pk, 'place_code': place.pk, 'year': '2026', 'night_start': 1, 'night_end': 2, 'start_date': '2026-12-30'})
    require(result == {'success': True, 'batches': ['N1UAT26', 'N2UAT26']}, result)
    batch = w.TrtEntryBatches.objects.get(batches_code='N1UAT26')
    second = w.TrtEntryBatches.objects.get(batches_code='N2UAT26')
    require('2026-12-30' in batch.comments and '2026-12-31' in second.comments, 'Batch dates mismatch')
    require(w.TrtEntryBatchOrganisation.objects.filter(trtentrybatch=batch, organisation=org.code).exists(), 'Organisation association missing')
    print('PASS rendered batch-create page, SQL Server batch creation and organisation/date persistence')

    entry = w.TrtDataEntry.objects.create(entry_batch=batch, user_entry_id=1, flipper_tag_check_id='N', pit_tag_check_id='N', injury_check_id='N', scar_check_id='N', **boolean_fields(w.TrtDataEntry))
    detail_url = reverse('wamtram2:entry_batch_detail', args=[batch.pk])
    delete_url = reverse('wamtram2:delete_entry', args=[entry.pk, batch.pk])
    detail = client.get(detail_url)
    contains(detail, 'delete-entry-btn')
    contains(detail, delete_url)
    # Validate CSRF enforcement before the real deletion.
    response_ok(client.post(delete_url), 403)
    response = client.post(delete_url, {'csrfmiddlewaretoken': client.cookies['csrftoken'].value})
    response_ok(response, 302)
    require(not w.TrtDataEntry.objects.filter(pk=entry.pk).exists(), 'Entry still present')
    response_ok(client.get(detail_url))
    print('PASS rendered batch detail, CSRF enforcement, SQL Server entry delete and reload')



def run_incident(client):
    marine_species = Species.objects.create(common_name='Synthetic marine species', scientific_name='Synthetic test species')
    incident_url = reverse('marine_mammal_incidents:create_incident')
    contains(client.get(incident_url), 'file-upload-forms')
    incident_data = {'incident_date': '2026-12-30', 'species': marine_species.pk, 'number_of_animals': 1,
                     'incident_type': 'Stranding', 'sex': 'Unknown', 'age_class': 'Unknown', 'condition_when_found': 'Unknown',
                     'outcome': 'Unknown', 'location_name': 'Synthetic UAT', 'geo_location': 'POINT (115 -32)', 'comments': 'Synthetic only'}
    def upload_data(total, initial):
        return {**incident_data, 'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
                'uploaded_file_set-TOTAL_FORMS': total, 'uploaded_file_set-INITIAL_FORMS': initial,
                'uploaded_file_set-MIN_NUM_FORMS': 0, 'uploaded_file_set-MAX_NUM_FORMS': 1000}
    create = {**upload_data(2, 0), 'uploaded_file_set-0-title': 'First synthetic file', 'uploaded_file_set-0-file': SimpleUploadedFile('first.txt', b'first synthetic file'),
              'uploaded_file_set-1-title': 'Second synthetic file', 'uploaded_file_set-1-file': SimpleUploadedFile('second.txt', b'second synthetic file')}
    response = response_ok(client.post(incident_url, create, HTTP_X_REQUESTED_WITH='XMLHttpRequest'))
    require(response.json()['status'] == 'success', response.json())
    incident = Incident.objects.get(location_name='Synthetic UAT')
    require(incident.geo_location and incident.geo_location.x == 115 and incident.geo_location.y == -32, 'GIS point not persisted')
    first = Uploaded_file.objects.get(incident=incident, title='First synthetic file')
    second_file = Uploaded_file.objects.get(incident=incident, title='Second synthetic file')
    with first.file.open('rb') as handle:
        require(handle.read() == b'first synthetic file', 'Attachment contents mismatch')
    update_url = reverse('marine_mammal_incidents:update_incident', args=[incident.pk])
    contains(client.get(update_url), 'First synthetic file')
    update = {**upload_data(2, 2), 'uploaded_file_set-0-id': first.pk, 'uploaded_file_set-0-title': first.title,
              'uploaded_file_set-1-id': second_file.pk, 'uploaded_file_set-1-title': second_file.title, 'uploaded_file_set-1-DELETE': 'on'}
    response = response_ok(client.post(update_url, update, HTTP_X_REQUESTED_WITH='XMLHttpRequest'))
    require(response.json()['status'] == 'success', response.json())
    require(Uploaded_file.objects.filter(incident=incident).count() == 1 and not Uploaded_file.objects.filter(pk=second_file.pk).exists(), 'Attachment removal not persisted')
    contains(client.get(update_url), 'First synthetic file')
    export = response_ok(client.get(reverse('marine_mammal_incidents:export_data'), {'format': 'csv'}))
    require(b'Synthetic UAT' in export.content and b'-32' in export.content and b'115' in export.content, 'GIS CSV export missing fixture')
    print('PASS rendered incident form, PostGIS point, real upload/update/delete/reload and CSV export')


if __name__ == '__main__':
    main()
