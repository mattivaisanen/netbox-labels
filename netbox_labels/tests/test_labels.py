import json

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import ObjectType
from dcim.models import Device

from .. import NetBoxLabelsConfig, layout, placeholders, plugin_settings
from ..forms import LabelLogoForm
from ..models import LabelTemplate
from .utils import make_device, make_user

PLUGIN_CONFIG = {'netbox_labels': {**NetBoxLabelsConfig.default_settings, 'netbox_url': 'https://www.netbox.example.com'}}


def url(name, *args):
    return reverse(f'plugins:netbox_labels:{name}', args=args)


class PlaceholderTests(TestCase):
    def setUp(self):
        self.device = make_device(serial='SN123', description='Core switch')

    def test_fields_relations_and_specials(self):
        resolve = placeholders.resolve
        self.assertEqual(resolve('{name} @ {site.name}', self.device), 'edge-1 @ Site A')
        self.assertEqual(resolve('{device_type.manufacturer}', self.device), 'Maker')
        self.assertEqual(resolve('{type} #{id}', self.device), f'Device #{self.device.pk}')
        self.assertEqual(resolve('{status}', self.device), 'Active')
        self.assertEqual(resolve('{no_such_field}', self.device), '')

    def test_text_with_only_empty_fields_is_empty(self):
        self.assertEqual(placeholders.resolve('S/N {asset_tag}', self.device), '')
        self.assertEqual(placeholders.resolve('S/N {serial}', self.device), 'S/N SN123')
        self.assertEqual(placeholders.resolve('Plain text', self.device), 'Plain text')

    def test_private_and_secret_names_are_refused(self):
        self.assertEqual(placeholders.resolve_path(self.device, '_state'), '')
        self.assertEqual(placeholders.resolve_path(self.device, 'site.password'), '')

    @override_settings(PLUGINS_CONFIG=PLUGIN_CONFIG)
    def test_qr_text_is_short(self):
        self.assertEqual(placeholders.qr_text(self.device), f'netbox.example.com/dcim/devices/{self.device.pk}')


class LayoutTests(TestCase):
    def test_clean_fills_defaults_and_squares_qr(self):
        cleaned = layout.clean({'elements': [
            {'type': 'qr', 'x': 1, 'y': 1, 'w': 20, 'h': 12},
            {'type': 'text', 'x': 1, 'y': 1, 'w': 10, 'h': 5, 'align': 'sideways'},
            {'type': 'line', 'x': 80, 'y': 1, 'w': 5, 'h': 1},  # outside a 50 mm label
        ]}, 50, 25)
        qr, text = cleaned['elements']
        self.assertEqual((qr['w'], qr['h']), (12, 12))
        self.assertEqual(text['align'], 'left')
        self.assertTrue(text['fit'])

    def test_unknown_type_is_refused(self):
        with self.assertRaises(ValidationError):
            layout.clean({'elements': [{'type': 'video'}]}, 50, 25)


class PageTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user(is_superuser=True))
        self.device = make_device()
        self.template = LabelTemplate.objects.create(name='Test', width=50, height=25, layout={'elements': [
            {'id': 'n', 'type': 'text', 'x': 1, 'y': 1, 'w': 20, 'h': 8, 'text': '{name}'},
            {'id': 'q', 'type': 'qr', 'x': 25, 'y': 1, 'w': 20, 'h': 20},
        ]})
        self.template.object_types.add(ObjectType.objects.get_for_model(self.device))

    def test_pages_load(self):
        print_url = url('print') + f'?object_type=dcim.device&pk={self.device.pk}'
        for page in [
            url('labeltemplate_list'), url('labeltemplate', self.template.pk), url('labeltemplate_add'),
            url('labeltemplate_edit', self.template.pk), url('labellogo_list'), url('labellogo_add'), print_url,
            url('settings'), url('settings') + '?tab=buttons', url('device_bulk_add'),
        ]:
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 200)

    def test_print_button_and_page(self):
        response = self.client.get(reverse('dcim:device', args=[self.device.pk]))
        self.assertContains(response, 'Print label')
        response = self.client.get(url('print') + f'?object_type=dcim.device&pk={self.device.pk}')
        self.assertContains(response, '"{name}": "edge-1"')

    @override_settings(PLUGINS_CONFIG=PLUGIN_CONFIG)
    def test_settings_page_overrides_configuration(self):
        self.client.post(url('settings') + '?tab=qr', {
            'netbox_url': 'https://www.netbox.example.com', 'qr_strip_www': 'on', 'qr_strip_trailing_slash': 'on',
            'qr_error_correction': 'M',
        })
        self.assertEqual(placeholders.qr_text(self.device), f'https://netbox.example.com/dcim/devices/{self.device.pk}')
        self.assertEqual(plugin_settings.source('qr_error_correction'), 'saved')
        self.client.post(url('settings') + '?tab=qr', {'reset': 'qr_strip_scheme'})
        self.assertEqual(placeholders.qr_text(self.device), f'netbox.example.com/dcim/devices/{self.device.pk}')

    def test_preview_data(self):
        response = self.client.get(url('preview_data'), {'object_type': 'dcim.device', 'text': '{site}'})
        data = response.json()
        self.assertEqual(data['object']['texts'], {'{site}': 'Site A'})
        self.assertIn('name', data['suggestions'])

    def test_api_stores_cleaned_layout(self):
        response = self.client.post('/api/plugins/labels/templates/', json.dumps({
            'name': 'From API', 'width': 40, 'height': 20, 'object_types': ['dcim.device'],
            'layout': {'elements': [{'type': 'text', 'x': 1, 'y': 1, 'w': 10, 'h': 5}]},
        }), content_type='application/json')
        self.assertEqual(response.status_code, 201, response.content)
        stored = LabelTemplate.objects.get(name='From API').layout['elements'][0]
        self.assertEqual(stored['text'], '{name}')


class LogoFormTests(TestCase):
    def test_renamed_file_is_refused(self):
        upload = SimpleUploadedFile('logo.png', b'not really a png', content_type='image/png')
        form = LabelLogoForm(data={'name': 'Fake'}, files={'upload': upload})
        self.assertFalse(form.is_valid())
        self.assertIn('upload', form.errors)

    def test_svg_becomes_data_uri(self):
        upload = SimpleUploadedFile('logo.svg', b'<svg xmlns="http://www.w3.org/2000/svg"></svg>')
        form = LabelLogoForm(data={'name': 'Real'}, files={'upload': upload})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertTrue(form.save().image.startswith('data:image/svg+xml;base64,'))


class DeviceBulkAddTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user(is_superuser=True))
        first = make_device()
        self.form = {
            'device_type': first.device_type.pk, 'role': first.role.pk, 'site': first.site.pk,
            'status': 'active', 'name_pattern': 'sw-[01-03]',
        }

    def test_pattern_adds_devices_and_opens_print_page(self):
        template = LabelTemplate.objects.create(name='Device label', width=50, height=25)
        template.object_types.set([ObjectType.objects.get_for_model(Device)])
        response = self.client.post(url('device_bulk_add'), {
            **self.form, 'serials': 'A1\nA2\nA3', 'label_template': template.pk,
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn(url('print'), response.url)
        self.assertEqual(
            list(Device.objects.filter(name__startswith='sw-').order_by('name').values_list('name', 'serial')),
            [('sw-01', 'A1'), ('sw-02', 'A2'), ('sw-03', 'A3')],
        )

    def test_one_bad_device_adds_none(self):
        # sw-02 already exists at the site, so the whole batch is refused.
        make_device(name='sw-02')
        response = self.client.post(url('device_bulk_add'), self.form)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Device.objects.filter(name__in=['sw-01', 'sw-03']).exists())

    def test_serial_count_must_match(self):
        response = self.client.post(url('device_bulk_add'), {**self.form, 'serials': 'A1\nA2'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Device.objects.filter(name='sw-01').exists())
