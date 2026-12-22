"""
Starting label templates, one for each common shape. Change or delete them
freely; they are only a starting point.

Object types are linked where NetBox already has them. On a brand new
NetBox they are created only after all migrations, so the missing ones are
noted in MISSING_TYPES and linked then (see starter_types.py).
"""
from decimal import Decimal

from django.db import migrations


#: {template pk: ['app_label.model', ...]} that this run of migrate could not link yet.
MISSING_TYPES = {}


def text(id, x, y, w, h, value, size, **extra):
    element = {
        'id': id, 'type': 'text', 'x': x, 'y': y, 'w': w, 'h': h, 'text': value, 'font': 'sans', 'size': size,
        'bold': False, 'italic': False, 'upper': False, 'align': 'left', 'valign': 'middle', 'wrap': False,
        'fit': True, 'invert': False,
    }
    element.update(extra)
    return element


TEMPLATES = [
    {
        'name': 'Device 2:1',
        'description': 'Logo, name and description beside a QR code. For servers, switches and other devices.',
        'width': 50, 'height': 25, 'types': ['dcim.device', 'virtualization.virtualmachine'],
        'elements': [
            {'id': 'logo', 'type': 'logo', 'x': 2, 'y': 2, 'w': 23, 'h': 5, 'align': 'left', 'valign': 'middle'},
            text('name', 2, 8, 23, 8, '{name}', 14, bold=True),
            text('desc', 2, 16.5, 23, 6.5, '{description}', 7, wrap=True, valign='top'),
            {'id': 'qr', 'type': 'qr', 'x': 27, 'y': 2, 'w': 21, 'h': 21},
        ],
    },
    {
        'name': 'Asset strip 4:1',
        'description': 'QR code with the name and serial number, for narrow tape.',
        'width': 60, 'height': 15, 'types': ['dcim.device', 'dcim.module', 'dcim.rack'],
        'elements': [
            {'id': 'qr', 'type': 'qr', 'x': 1.5, 'y': 1.5, 'w': 12, 'h': 12},
            text('name', 15.5, 1.5, 43, 7, '{name}', 12, bold=True),
            {'id': 'rule', 'type': 'line', 'x': 15.5, 'y': 9, 'w': 43, 'h': 0.3},
            text('serial', 15.5, 9.8, 43, 3.7, 'S/N {serial}', 7),
        ],
    },
    {
        'name': 'Patch panel 4:1 (no QR)',
        'description': 'Large centred name with a smaller line under it. For patch panels, switches and shelves.',
        'width': 60, 'height': 15, 'types': ['dcim.device'],
        'elements': [
            text('name', 2, 1.5, 56, 7.5, '{name}', 18, bold=True, align='center', upper=True),
            {'id': 'rule', 'type': 'line', 'x': 15, 'y': 9.6, 'w': 30, 'h': 0.3},
            text('desc', 2, 10.4, 56, 3.4, '{description}', 7, align='center'),
        ],
    },
    {
        'name': 'Square 1:1',
        'description': 'A large QR code with the name under it. Fits racks, sites and rooms.',
        'width': 30, 'height': 30,
        'types': ['dcim.device', 'dcim.rack', 'dcim.site', 'dcim.location', 'circuits.circuit'],
        'elements': [
            {'id': 'qr', 'type': 'qr', 'x': 4, 'y': 1.5, 'w': 22, 'h': 22},
            text('name', 1.5, 24, 27, 4.5, '{object}', 9, bold=True, align='center'),
        ],
    },
]


def create(apps, schema_editor):
    LabelTemplate = apps.get_model('netbox_labels', 'LabelTemplate')
    ObjectType = apps.get_model('core', 'ObjectType')
    for spec in TEMPLATES:
        if LabelTemplate.objects.filter(name=spec['name']).exists():
            continue
        template = LabelTemplate.objects.create(
            name=spec['name'], description=spec['description'],
            width=Decimal(spec['width']), height=Decimal(spec['height']),
            layout={'version': 1, 'margin': 1.5, 'elements': spec['elements']},
        )
        for label in spec['types']:
            app_label, model = label.split('.')
            object_type = ObjectType.objects.filter(app_label=app_label, model=model).first()
            if object_type is not None:
                template.object_types.add(object_type)
            else:
                MISSING_TYPES.setdefault(template.pk, []).append(label)


def remove(apps, schema_editor):
    apps.get_model('netbox_labels', 'LabelTemplate').objects.filter(name__in=[t['name'] for t in TEMPLATES]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('netbox_labels', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create, remove),
    ]
