# Installation, upgrading and uninstalling

## Installing

1. Install the package into the Python environment NetBox runs in
   (usually `/opt/netbox/venv`):

   ```bash
   source /opt/netbox/venv/bin/activate
   pip install git+https://github.com/mattivaisanen/netbox-labels.git@v0.2.0
   ```

   To keep it installed across NetBox upgrades, add the same line to
   `/opt/netbox/local_requirements.txt`.

2. Enable the plugin in `configuration.py`:

   ```python
   PLUGINS = ['netbox_labels']
   PLUGINS_CONFIG = {
       'netbox_labels': {
           'netbox_url': 'https://netbox.example.com',
       },
   }
   ```

   `netbox_url` is the address people open NetBox with. QR codes are built
   from it. See [Configuration](configuration.md) for the other settings.

3. Create the tables and restart NetBox:

   ```bash
   cd /opt/netbox/netbox
   python manage.py migrate netbox_labels
   sudo systemctl restart netbox
   ```

No `collectstatic` is needed: the plugin serves its own scripts and styles.

### Docker

With netbox-docker, add the package to `plugin_requirements.txt`, enable
it in `configuration/plugins.py`, and rebuild the image. Migrations run when
the container starts.

### Permissions

| Permission | Allows |
|---|---|
| `netbox_labels.view_labeltemplate` | Seeing templates and printing labels with them |
| `netbox_labels.add_labeltemplate`, `change_labeltemplate` | Designing templates |
| `netbox_labels.delete_labeltemplate` | Deleting templates |
| `netbox_labels.view_labellogo` | Seeing logos, and picking one for a template |
| `netbox_labels.add_labellogo`, `change_labellogo` | Uploading and replacing logos |
| `netbox_labels.delete_labellogo` | Deleting logos |

Printing also needs view permission on the objects being labelled, and on
the related objects their fields come from: `{site.name}` on a device label
needs permission to view the site. Fields the user may not view print empty.
A template's logo prints for everyone who may view the template.

Only superusers can open **Labels → Settings**.

## Upgrading

```bash
pip install --upgrade --force-reinstall --no-deps git+https://github.com/mattivaisanen/netbox-labels.git@v0.2.0
cd /opt/netbox/netbox && python manage.py migrate netbox_labels
```

Then restart NetBox. Browsers pick up the new scripts by themselves.

## Uninstalling

1. Optionally drop the tables while the plugin is still installed:

   ```bash
   python manage.py migrate netbox_labels zero
   ```

2. Remove `netbox_labels` from `PLUGINS` and `PLUGINS_CONFIG`, restart
   NetBox, then `pip uninstall netbox-labels`.
