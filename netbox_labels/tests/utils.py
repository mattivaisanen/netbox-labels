from core.models import ObjectType
from dcim.models import Device, DeviceRole, DeviceType, Manufacturer, Site
from users.models import ObjectPermission, User


def make_user(username='admin', **fields):
    return User.objects.create_user(username=username, password='x', **fields)


def grant(user, model, action='view', constraints=None):
    """Gives `user` an object permission on `model`."""
    permission = ObjectPermission.objects.create(
        name=f'{action} {model._meta.label_lower}', actions=[action], constraints=constraints,
    )
    permission.object_types.add(ObjectType.objects.get_for_model(model))
    permission.users.add(user)


def make_device(name='edge-1', **fields):
    site, _ = Site.objects.get_or_create(name='Site A', slug='site-a')
    manufacturer, _ = Manufacturer.objects.get_or_create(name='Maker', slug='maker')
    device_type, _ = DeviceType.objects.get_or_create(manufacturer=manufacturer, model='Box', slug='box')
    if 'role' not in fields:
        fields['role'], _ = DeviceRole.objects.get_or_create(name='Router', slug='router')
    return Device.objects.create(name=name, site=site, device_type=device_type, **fields)
