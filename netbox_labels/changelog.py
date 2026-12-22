"""
Writes changes made on the Settings page to NetBox's change log.

Saved settings are plain rows without a page of their own, so NetBox does
not log them by itself.
"""
import uuid

from core.choices import ObjectChangeActionChoices
from core.models import ObjectChange
from netbox.context import current_request


def record(row, user, before, after, created=False):
    """
    One entry for the PluginSetting `row`. `after` is None when the setting
    goes back to its configuration.py value.
    """
    if user is None:
        return
    if created:
        action = ObjectChangeActionChoices.ACTION_CREATE
    elif after is None:
        action = ObjectChangeActionChoices.ACTION_DELETE
    else:
        action = ObjectChangeActionChoices.ACTION_UPDATE
    request = current_request.get()
    ObjectChange.objects.create(
        user=user,
        # Entries of one request share its ID, so NetBox shows them together.
        request_id=getattr(request, 'id', None) or uuid.uuid4(),
        action=action,
        changed_object=row,
        prechange_data=None if created else {'key': row.key, 'value': before},
        postchange_data=None if after is None else {'key': row.key, 'value': after},
    )
