# Developer guide

How the plugin is put together. Read this before changing how labels are
drawn or what a layout may contain.

## Ground rules

- **NetBox 4.7+ only**, through documented plugin extension points:
  generic views, `register_model_view`, `PluginTemplateExtension`. Nothing
  in NetBox is patched. `labeltemplate_edit.html` repeats the layout of
  NetBox's `htmx/form.html`: compare the two on each NetBox upgrade.
- **No extra packages.** QR codes are drawn in the browser by the vendored
  `assets/qrcode.js`.
- **One renderer.** `assets/label.js` draws every label: in the editor, on
  the template page and on the print page. The server only fills in field
  values and the QR text. What the editor shows is what prints.

## Module map

| Module | Responsibility |
|---|---|
| `models.py` | `LabelTemplate` (size, object types, logo, layout), `LabelLogo` (image as a `data:` URI), and plain `PluginSetting`. |
| `plugin_settings.py` | Settings superusers change on Labels → Settings, layered over `configuration.py`, read once per request. |
| `checks.py` | Warns about wrong values in `configuration.py`. |
| `changelog.py` | Writes Settings page changes to NetBox's change log; `PluginSetting` has no log of its own. |
| `logos.py` | Accepted logo types and sizes, and reading `data:` URIs. Used by the form, the API and the image view. |
| `editor_text.py` | The editor's texts, marked for translation. |
| `layout.py` | The layout format: element types and their defaults, `clean()` (validation and defaults, used by the model and the API), helpers. |
| `placeholders.py` | `{field}` resolution (fields and relations only, never methods, private or secret-looking names), view permission on related objects, the empty-text rule, the QR text and its shortening, field suggestions for the editor. |
| `views.py` | Standard views, the print page, Bulk Print, the Settings page, and two JSON endpoints for the editor: preview data and object search. |
| `template_content.py` | Print Label (object pages) and Print Labels (object lists). |
| `assets.py` | Serves `assets/` without `collectstatic`. A fingerprint of the file in the address renews browser caches. |
| `assets/label.js` | Label renderer: layout + data to SVG in millimetres. Text fitting measures with a canvas in the same font. |
| `assets/download.js` | Download SVG: the rendered `<svg>` as a standalone file, or many in an uncompressed ZIP written in place (no library). |
| `assets/editor.js` | The visual editor. Holds the layout in memory, writes it to the form's hidden fields on every change. |
| `forms.py`, `filtersets.py`, `tables.py`, `urls.py`, `navigation.py`, `search.py`, `api/` | Standard NetBox UI and REST API. |

## Layout format

See the docstring of `layout.py`. Rules worth knowing:

- Units are millimetres, font sizes points. The SVG's `viewBox` is the
  label in mm and its `width`/`height` are set in `mm`, so browsers print
  it at true size.
- New element keys need a default in `layout.TYPES` and in `DEFAULTS` in
  `editor.js`, and drawing code in `label.js`. Old layouts get the default
  through `clean()`.
- `clean()` never rejects geometry: values are clamped, and elements
  entirely outside the label are dropped.

## Colors

Pages and the editor take their colors from NetBox's `--tblr-*` variables and
classes, never from fixed values. Only the label itself is fixed: `label.js`
draws it black on white, because that is what prints.

## Text fitting

`label.js` shrinks a text in quarter points from its size until every line
fits the box width and all lines fit its height, wrapping again at each
size when wrapping is on. Widths are measured with `CanvasRenderingContext2D`
at 100 px and scaled, using the same font stack as the SVG.

## Permissions in placeholders

Views check the labelled object, `placeholders.py` every object after it.
`_viewable()` limits lists and `_may_view()` single objects to what the
request's user may view; answers are remembered on the request, so a print
job checks a shared site once. Tags and object types are always shown, as in
NetBox. Without a request, related objects come out empty: always pass it.

The template's logo is part of the template, so it is not checked again.

## Large print jobs

A web server may refuse addresses over about 4,000 characters, so the print
page also takes its fields as a POST. The list button uses that for long
selections, and Bulk Print passes its filters instead of IDs. Those filters
are fields of NetBox's own list page of the object type, found with
`get_view(model, 'list')`; `forms.py` names the few that are shown.
`placeholders.load()` reads the related objects a template uses, and their
permissions, in a fixed number of queries.

## Editor texts

`editor.js` looks up its texts with `t('English text')`. Add each new text
to `editor_text.py` too; a test compares them.

## QR text

`placeholders.qr_text()` is `netbox_url` (or the request's address) plus
the object's `get_absolute_url()`, then `shorten()`. New installs keep
`https://`: migration 0003 leaves a mark on them (`NEW_INSTALL` in
`plugin_settings.py`), which installs from before 0.2.0 do not have. NetBox's
`CommonMiddleware` redirects a GET without the trailing slash, so it can be
dropped.

## Tests

```bash
cd /opt/netbox/netbox
python manage.py test netbox_labels --keepdb
```

Pull requests run them on the newest supported NetBox. Before a release,
run the workflow by hand from the Actions tab: that also tests the oldest.

## Releasing

1. Set the version in `pyproject.toml` and `netbox_labels/__init__.py`, and
   date the changelog entry.
2. After the merge, run the workflow by hand.
3. Tag the merge commit `vX.Y.Z` and publish a GitHub release with the
   changelog entry.
