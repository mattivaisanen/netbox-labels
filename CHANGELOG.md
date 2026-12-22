# Changelog

## 0.1.0 (unreleased)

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
- Conditional separators between fields, `{asset_tag}[ | ]{serial}`,
  printed only when both fields have a value.
- IP addresses on labels print without the mask.
- Fields of related objects, such as `{site.name}`, follow NetBox's view
  permissions. **Labels can lose text:** a field prints empty for users who
  may not view the related object. Grant them view permission to print it.
- Wireless pre-shared keys never print. This also leaves out custom fields
  with `psk`, `plaintext` or `digest` in their name.
- The editor's live preview needs permission to add or change templates.
