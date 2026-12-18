from dcim.models import Device, DeviceRole, DeviceType, Manufacturer, Site
from users.models import User


def make_user(username='admin', **fields):
    return User.objects.create_user(username=username, password='x', **fields)


def make_device(name='edge-1', **fields):
    site, _ = Site.objects.get_or_create(name='Site A', slug='site-a')
    manufacturer, _ = Manufacturer.objects.get_or_create(name='Maker', slug='maker')
    device_type, _ = DeviceType.objects.get_or_create(manufacturer=manufacturer, model='Box', slug='box')
    if 'role' not in fields:
        fields['role'], _ = DeviceRole.objects.get_or_create(name='Router', slug='router')
    return Device.objects.create(name=name, site=site, device_type=device_type, **fields)
