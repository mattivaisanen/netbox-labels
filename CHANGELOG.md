# Changelog

## 0.2.0 (2026-12-22)

New:

- Bulk Print has a choice of object type, such as racks and cables, with
  filters for each type.
- Conditional separators between fields, `{asset_tag}[ | ]{serial}`,
  printed only when both fields have a value.
- `{primary_ip}` prints the address NetBox prefers, IPv4 or IPv6.
- The editor says so when a field never prints because of its name.
- Changes on the Settings page are in NetBox's change log.
- `manage.py` commands warn about wrong values in `configuration.py`.
- The editor's texts can be translated. No translations are included yet.

Changed:

- The Bulk Print menu item requires permission to view label templates instead
  of devices.
- QR codes keep `https://` on new installs, so that every phone sees a link.
  Installs from before 0.2.0 print the same codes as today. Change it with
  `qr_strip_scheme` or on the Settings page.
- Fields of related objects, such as `{site.name}`, follow NetBox's view
  permissions. **Labels can lose text:** a field prints empty for users who
  may not view the related object. Grant them view permission to print it.
- Wireless pre-shared keys never print. This also leaves out custom fields
  with `psk`, `plaintext` or `digest` in their name.
- The editor's live preview needs permission to add or change templates.
- Custom fields print what NetBox shows: the label of a choice instead of
  its stored value, and the name of an object instead of its ID.
- Whole numbers print without decimals: rack position "12", not "12.0".
- IP addresses print without the mask.
- Logos sent to the REST API pass the same type and size checks as
  uploaded files. Logos already stored are kept as they are.
- Colors come from NetBox's theme, in light and dark mode. Printed labels
  stay black on white.
- Buttons and the **Label Logos** menu item are named like NetBox's own.
- Python 3.12 or later is required, as in NetBox 4.7.
- The print page links to Label Templates when no template fits the object.
- All texts are reviewed and use clear, standard English. *Print buttons on*
  is now *Object types with print buttons* and *Where* is *Location*. Stored
  values, settings and API fields keep their names; column headings in exports
  and label texts in the API follow the new texts.

Fixed:

- **Print Labels** was missing above object lists.
- Printing several hundred labels failed with "URI Too Long" on some web
  servers. When more than 500 are picked, the print page now says that
  only the first 500 are shown.
- Browsers could keep using old scripts for a week after an upgrade.
- The print page is faster with many labels, and the logo list and the
  template editor no longer load every logo in full.
- The Templates column of the logo list showed no number.
- The logo list had an Import button that led nowhere.
- Malformed input gave a server error in a few places.
- On a brand new NetBox the starter templates had no object types, so none of
  them could be used before editing.

## 0.1.0 (2026-12-16)

First test build.

- Label templates with a size in millimetres and the object types they
  are for, edited in a visual editor: texts with fields, QR code, logo,
  lines and boxes; snapping, alignment, spacing, undo and redo; a live
  preview with any object.
- Label logos, stored in the database.
- Print page sized to the label, one label per page, with copies.
- Print label button on object pages and Print labels above object lists.
- Short QR links (no scheme, `www.` or trailing slash).
- Four starting templates: 2:1 with QR code, 4:1 strip with QR code, 4:1
  text only, 1:1 with QR code.
- REST API for templates and logos.
- Own Labels tab in the navigation bar, and a Settings page for
  superusers that overrides `configuration.py`.
- Bulk Print: labels for every device matching a site, role and other
  choices.
- Print page inside NetBox's layout, with one tab per template; printing
  still gives only the labels, one per page.
- Download SVG on the print page (one file, or a ZIP for several labels)
  and on the template page.
