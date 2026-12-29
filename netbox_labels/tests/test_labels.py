import base64
import json
import os
import re

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.models import ObjectChange, ObjectType
from dcim.models import Device, DeviceRole, Interface, Rack, Site
from extras.models import CustomField, CustomFieldChoiceSet, Tag
from ipam.models import IPAddress
from users.models import User
from wireless.models import WirelessLAN

from .. import NetBoxLabelsConfig, assets, editor_text, layout, logos, placeholders, plugin_settings
from ..forms import LabelLogoForm
from ..models import LabelLogo, LabelTemplate, PluginSetting
from .utils import grant, make_device, make_user

PLUGIN_CONFIG = {'netbox_labels': {**NetBoxLabelsConfig.default_settings, 'netbox_url': 'https://www.netbox.example.com'}}


def url(name, *args):
    return reverse(f'plugins:netbox_labels:{name}', args=args)


def request_by(user):
    """A request made by `user`, for filling in placeholders."""
    request = RequestFactory().get('/')
    request.user = user
    return request


class StarterTemplateTests(TestCase):
    def test_linked_on_a_new_netbox(self):
        """The test database is a brand new NetBox: object types did not exist when the templates were made."""
        types = LabelTemplate.objects.get(name='Square 1:1').object_types.values_list('model', flat=True)
        self.assertEqual(set(types), {'device', 'rack', 'site', 'location', 'circuit'})


class PlaceholderTests(TestCase):
    def setUp(self):
        self.device = make_device(serial='SN123', description='Core switch')
        self.request = request_by(make_user(is_superuser=True))

    def test_fields_relations_and_specials(self):
        resolve = placeholders.resolve
        self.assertEqual(resolve('{name} @ {site.name}', self.device, self.request), 'edge-1 @ Site A')
        self.assertEqual(resolve('{device_type.manufacturer}', self.device, self.request), 'Maker')
        self.assertEqual(resolve('{type} #{id}', self.device), f'Device #{self.device.pk}')
        self.assertEqual(resolve('{status}', self.device), 'Active')
        self.assertEqual(resolve('{no_such_field}', self.device), '')

    def test_text_with_only_empty_fields_is_empty(self):
        self.assertEqual(placeholders.resolve('S/N {asset_tag}', self.device), '')
        self.assertEqual(placeholders.resolve('S/N {serial}', self.device), 'S/N SN123')
        self.assertEqual(placeholders.resolve('Plain text', self.device), 'Plain text')

    def test_separator_needs_a_value_on_both_sides(self):
        resolve = placeholders.resolve
        self.assertEqual(resolve('{serial}[ - ]{description}', self.device), 'SN123 - Core switch')
        self.assertEqual(resolve('{asset_tag}[ - ]{serial}', self.device), 'SN123')
        self.assertEqual(resolve('{serial}[, ]{asset_tag}[, ]{name}', self.device), 'SN123, edge-1')
        self.assertEqual(resolve('[x] {serial}', self.device), '[x] SN123')

    def test_ip_address_prints_without_mask(self):
        device = make_device(name='edge-2', primary_ip4=IPAddress.objects.create(address='192.0.2.10/24'))
        self.assertEqual(placeholders.resolve('{primary_ip4}', device, self.request), '192.0.2.10')
        self.assertEqual(placeholders.resolve('{primary_ip4.address}', device, self.request), '192.0.2.10')

    def test_private_and_secret_names_are_refused(self):
        self.assertEqual(placeholders.resolve_path(self.device, '_state'), '')
        self.assertEqual(placeholders.resolve_path(self.device, 'site.password'), '')
        self.assertEqual(placeholders.resolve_path(WirelessLAN(ssid='Guest', auth_psk='abc'), 'auth_psk'), '')

    @override_settings(PLUGINS_CONFIG=PLUGIN_CONFIG)
    def test_qr_text_is_short(self):
        self.assertEqual(placeholders.qr_text(self.device), f'https://netbox.example.com/dcim/devices/{self.device.pk}')
        # Installed before 0.2.0: the codes stay as they were.
        PluginSetting.objects.filter(key=plugin_settings.NEW_INSTALL).delete()
        self.assertEqual(placeholders.qr_text(self.device), f'netbox.example.com/dcim/devices/{self.device.pk}')


class PermissionTests(TestCase):
    """Labels only show related objects the user may view."""

    def setUp(self):
        self.device = make_device()
        for name in ('eth0', 'eth1'):
            Interface.objects.create(device=self.device, name=name, type='1000base-t')
        self.device.tags.add(Tag.objects.create(name='Spare', slug='spare'))
        self.user = make_user('viewer')
        grant(self.user, Device)

    def resolve(self, text):
        # A fresh user and request each time, as permissions are cached on both.
        return placeholders.resolve(text, self.device, request_by(User.objects.get(pk=self.user.pk)))

    def test_related_objects_need_view_permission(self):
        self.assertEqual(self.resolve('{name}'), 'edge-1')
        self.assertEqual(self.resolve('{tags}'), 'Spare')
        for text in ('{site}', '{site.name}', '{device_type.manufacturer}', '{interfaces}'):
            with self.subTest(text=text):
                self.assertEqual(self.resolve(text), '')

        grant(self.user, Site)
        grant(self.user, Interface, constraints={'name': 'eth0'})
        self.assertEqual(self.resolve('{site.name}'), 'Site A')
        self.assertEqual(self.resolve('{interfaces}'), 'eth0')

    def test_preview_needs_add_or_change_permission(self):
        self.client.force_login(self.user)
        query = {'object_type': 'dcim.device', 'text': '{name} {site.name}'}
        grant(self.user, LabelTemplate)
        self.assertEqual(self.client.get(url('preview_data'), query).status_code, 403)
        grant(self.user, LabelTemplate, 'change')
        response = self.client.get(url('preview_data'), query)
        self.assertEqual(response.json()['object']['texts'], {query['text']: 'edge-1 '})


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
        with self.assertRaises(ValidationError):
            layout.clean({'elements': [{'type': ['text']}]}, 50, 25)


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
            url('settings'), url('settings') + '?tab=buttons', url('bulk_print'),
        ]:
            with self.subTest(page=page):
                self.assertEqual(self.client.get(page).status_code, 200)

    def test_lists_have_no_buttons_without_a_page(self):
        LabelLogo.objects.create(name='Mark', image='data:image/png;base64,')
        for page in ('labeltemplate_list', 'labellogo_list'):
            with self.subTest(page=page):
                self.assertNotContains(self.client.get(url(page)), '="None"')

    def test_print_button_and_page(self):
        response = self.client.get(reverse('dcim:device', args=[self.device.pk]))
        self.assertContains(response, 'Print Label')
        self.assertContains(self.client.get(reverse('dcim:device_list')), 'Print Labels')
        response = self.client.get(url('print') + f'?object_type=dcim.device&pk={self.device.pk}')
        self.assertContains(response, '"{name}": "edge-1"')
        self.assertContains(response, 'Download SVG')

    @override_settings(PLUGINS_CONFIG=PLUGIN_CONFIG)
    def test_settings_page_overrides_configuration(self):
        self.client.post(url('settings') + '?tab=qr', {
            'netbox_url': 'https://www.netbox.example.com', 'qr_strip_www': 'on', 'qr_strip_trailing_slash': 'on',
            'qr_error_correction': 'M', 'qr_strip_scheme': 'on',
        })
        self.assertEqual(placeholders.qr_text(self.device), f'netbox.example.com/dcim/devices/{self.device.pk}')
        self.assertEqual(plugin_settings.source('qr_error_correction'), 'saved')
        self.client.post(url('settings') + '?tab=qr', {'reset': 'qr_strip_scheme'})
        self.assertEqual(placeholders.qr_text(self.device), f'https://netbox.example.com/dcim/devices/{self.device.pk}')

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


    def test_bad_input_is_not_a_server_error(self):
        for name, query in [
            ('print', {'object_type': 'dcim.device', 'pk': '²', 'template': '²'}),
            ('print', {'object_type': 'dcim.device', 'pk': '9' * 30}),
            ('preview_data', {'object_type': 'dcim.device', 'pk': '9' * 30}),
            ('object_search', {'object_type': 'dcim.device', 'q': '²'}),
            ('bulk_print', {'show': 1, 'site_id': 'x'}),
            ('bulk_print', {'show': 1, 'object_type': 'x'}),
            ('bulk_print', {'object_type': 'dcim.rack', 'site_id': 'x'}),
        ]:
            with self.subTest(name=name, query=query):
                self.assertEqual(self.client.get(url(name), query).status_code, 200)
        # A type without a page of its own.
        response = self.client.get(url('preview_data'), {'object_type': 'contenttypes.contenttype'})
        self.assertEqual(response.status_code, 404)

    def test_setting_changes_are_logged(self):
        self.client.post(url('settings') + '?tab=buttons', {'button_models': 'dcim.rack'})
        self.client.post(url('settings') + '?tab=buttons', {'reset': 'button_models'})
        changes = ObjectChange.objects.filter(object_repr='button_models').order_by('time')
        self.assertEqual([change.action for change in changes], ['create', 'delete'])
        self.assertEqual(changes[0].postchange_data['value'], 'dcim.rack')
        self.assertEqual(self.client.get(reverse('core:objectchange_list')).status_code, 200)
        self.assertEqual(self.client.get(changes[0].get_absolute_url()).status_code, 200)


class CustomFieldTests(TestCase):
    def test_values_print_as_netbox_shows_them(self):
        choices = CustomFieldChoiceSet.objects.create(name='Colours', extra_choices=[['r', 'Red'], ['b', 'Blue']])
        device_type = ObjectType.objects.get_for_model(Device)
        for name, field_type, extra in [
            ('colour', 'select', {'choice_set': choices}),
            ('home', 'object', {'related_object_type': ObjectType.objects.get_for_model(Site)}),
            ('height', 'decimal', {}),
        ]:
            CustomField.objects.create(name=name, type=field_type, **extra).object_types.add(device_type)
        device = make_device()
        device.custom_field_data = {'colour': 'r', 'home': device.site.pk, 'height': 12.0}
        device.save()
        text = '{cf.colour}, {cf.home}, {cf.height}'
        admin, viewer = make_user(is_superuser=True), make_user('viewer')
        self.assertEqual(placeholders.resolve(text, device, request_by(admin)), 'Red, Site A, 12')
        self.assertEqual(placeholders.resolve(text, device, request_by(viewer)), 'Red, , 12')


class EditorTextTests(TestCase):
    def test_every_text_of_the_editor_can_be_translated(self):
        with open(os.path.join(assets.FOLDER, 'editor.js'), encoding='utf-8') as script:
            used = set(re.findall(r"\bt\(\s*'([^']+)'", script.read()))
        self.assertEqual(used - set(editor_text.TEXTS), set())


class LogoTests(TestCase):
    def test_api_checks_the_image_only_when_it_changes(self):
        self.client.force_login(make_user(is_superuser=True))
        image = 'data:image/png;base64,' + base64.b64encode(b'not really a png').decode()
        address = '/api/plugins/labels/logos/'
        response = self.client.post(address, {'name': 'Fake', 'image': image}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        # Stored before the check existed: can still be renamed.
        logo = LabelLogo.objects.create(name='Old', image=image)
        response = self.client.patch(f'{address}{logo.pk}/', {'name': 'New'}, content_type='application/json')
        self.assertEqual(response.status_code, 200)

    def test_logo_list_links_to_images_and_counts_templates(self):
        self.client.force_login(make_user(is_superuser=True))
        svg = '<svg xmlns="http://www.w3.org/2000/svg"></svg>'
        logo = LabelLogo.objects.create(name='Mark', image=logos.to_data_uri('image/svg+xml', svg.encode()))
        LabelTemplate.objects.create(name='With logo', logo=logo)
        response = self.client.get(url('labellogo_list'))
        self.assertNotContains(response, 'data:image/svg')
        self.assertContains(response, f'?logo_id={logo.pk}">1</a>')
        image = self.client.get(logo.image_url)
        self.assertEqual((image.content.decode(), image['Content-Type']), (svg, 'image/svg+xml'))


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


class BulkPrintTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user(is_superuser=True))
        self.router = make_device(name='router-1')
        switch_role = DeviceRole.objects.create(name='Switch', slug='switch')
        self.switches = [make_device(name=f'switch-{n}', role=switch_role) for n in (1, 2)]

    def test_filters_pick_the_devices(self):
        response = self.client.get(url('bulk_print'), {'show': 1, 'role_id': self.switches[0].role.pk})
        self.assertEqual(response.status_code, 302)
        # The print page gets the filters, not a list of IDs.
        self.assertNotIn('pk=', response.url)
        self.assertEqual(self.client.get(response.url).context['objects'], self.switches)

    def test_print_page_takes_many_rows_as_post(self):
        pks = [device.pk for device in reversed(self.switches)]
        data = {'object_type': 'dcim.device', 'pk': ','.join(map(str, pks))}
        response = self.client.post(url('print'), data)
        self.assertEqual([device.pk for device in response.context['objects']], pks)

    def test_print_page_queries_do_not_grow_with_the_labels(self):
        template = LabelTemplate.objects.create(name='T', layout={'elements': [
            {'type': 'text', 'x': 1, 'y': 1, 'w': 20, 'h': 8, 'text': '{site} {device_type.manufacturer} {tags}'},
        ]})
        template.object_types.add(ObjectType.objects.get_for_model(Device))
        address = url('print') + '?object_type=dcim.device&pk='
        self.client.get(address + str(self.router.pk))  # fills NetBox's own caches
        with CaptureQueriesContext(connection) as one:
            self.client.get(address + str(self.router.pk))
        with self.assertNumQueries(len(one)):
            self.client.get(address + ','.join(str(d.pk) for d in [self.router, *self.switches]))

    def test_no_match_stays_on_the_form(self):
        response = self.client.get(url('bulk_print'), {'show': 1, 'status': 'offline'})
        self.assertContains(response, 'No devices match the filters.')

    def test_other_object_types(self):
        site = self.router.site
        racks = [Rack.objects.create(name=f'R{n}', site=site) for n in (1, 2)]
        Rack.objects.create(name='R3', site=Site.objects.create(name='Site B', slug='site-b'))
        response = self.client.get(url('bulk_print'), {'show': 1, 'object_type': 'dcim.rack', 'site_id': site.pk})
        self.assertEqual(self.client.get(response.url).context['objects'], racks)
        # No starter template is for cables: the page offers to add one.
        cable = ObjectType.objects.get(app_label='dcim', model='cable')
        add_url = f"{url('labeltemplate_add')}?object_types={cable.pk}"
        self.assertContains(self.client.get(url('bulk_print'), {'object_type': 'dcim.cable'}), add_url)

    def test_only_types_the_user_may_view(self):
        user = make_user('viewer')
        self.client.force_login(user)
        self.assertEqual(self.client.get(url('bulk_print')).status_code, 403)
        grant(user, Rack)
        form = self.client.get(url('bulk_print')).context['form']
        self.assertEqual([value for value, _label in form.fields['object_type'].choices], ['dcim.rack'])
