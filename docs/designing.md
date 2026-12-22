# Designing labels

Templates are under **Labels → Label Templates**. Open one and press
**Edit**, or press **Add** for a new one.

## The template

| Field | Notes |
|---|---|
| Name, Description | Shown in the print menus. |
| Object types | What the template prints labels for. Objects of these types get the print buttons. |
| Logo | The image the template's logo element shows. Upload logos under **Labels → Label Logos**. |

## The editor

Below the fields is the editor: a toolbar, the label at screen size, and on
the right the selected element's properties and a list of all elements.

### Label size

The **Label** part of the toolbar sets the size in millimetres. The shape
buttons (1:1, 3:2, 2:1, 3:1, 4:1, 5:1) keep the width and change the
height to match. **Stock** lists common label sizes, and the rotate button
swaps width and height. **Margin** draws a dashed line inside the edge;
elements snap to it, but it does not print.

### Elements

| Element | Prints |
|---|---|
| Text | Text with fields filled in, see below. |
| QR code | A link to the object's page in NetBox. Always square. |
| Logo | The template's logo, scaled to fit without stretching. |
| Line | A filled bar, for separators or black areas. |
| Box | An outlined rectangle, with optional round corners. |

Elements are drawn in list order: those higher in the **Elements** list
print on top. The arrows in the list move them up and down.

### Moving and lining up

- Drag an element to move it, or drag a handle to resize it. Hold Shift
  to keep its shape.
- While dragging, elements snap to the label's edges and centre, the
  margin, and the edges and centres of the other elements. An orange line
  shows what they snapped to. Hold Alt to place freely, or turn snapping
  off with the magnet button.
- The grid button shows a 1 mm grid and snaps to half millimetres.
- Shift+click, or drag a box around elements, to select several. **Align**
  lines up their left edges, centres, right edges, tops, middles or
  bottoms. With one element selected, it aligns to the margin instead.
- **Space evenly** spreads three or more elements with equal gaps.
- **Same width** and **Same height** copy the size of the first selected
  element to the others.
- Type exact positions and sizes in the properties panel.

| Key | Does |
|---|---|
| Arrows | Move 0.5 mm (Shift: 5 mm) |
| Delete | Delete |
| Ctrl+D | Duplicate |
| Ctrl+A | Select all |
| Ctrl+Z, Ctrl+Shift+Z | Undo, redo |
| Ctrl+S | Save the template |
| Ctrl+wheel | Zoom |

### Texts and fields

A text can mix plain words with fields in braces, which are replaced with
the object's values:

| Field | Value |
|---|---|
| `{name}`, `{serial}`, `{asset_tag}`, `{description}`, ... | Any field of the object |
| `{site.name}`, `{rack.location}`, `{device_type.manufacturer}` | Fields of related objects, through dots |
| `{object}` | The object as NetBox names it |
| `{type}` | The object type, e.g. *Rack* |
| `{id}` | The object's ID |
| `{url}` | The link in the QR code |
| `{primary_ip}` | The primary address NetBox prefers, IPv4 or IPv6 |
| `{cf.inventory_code}` | A custom field, as NetBox shows it |
| `{tags}` | The object's tags |

IP addresses print without their mask: `{primary_ip4}` gives "192.0.2.10"
rather than "192.0.2.10/24".

Fields of related objects need permission to view those objects, and print
empty without it. The same template can therefore print less for one user
than for another.

Fields never print when their name contains `password`, `secret`, `token`,
`key`, `hash`, `psk`, `plaintext` or `digest`. That includes custom fields, such as
`{cf.key_number}`. The editor says so under the text.

**Insert field** lists the fields of the type being previewed.

When every field in a text is empty for an object, the whole text is left
off its label. `Bay {position}` prints nothing for an object with no
position, rather than a lone "Bay".

To put a separator between two fields only when both have a value, write
it in square brackets between them, with no space outside the brackets:
`{site}[ / ]{rack}` prints "Site A / R1", or just one of them when the
other is empty. Separators can chain: `{a}[, ]{b}[, ]{c}` lists whichever
of the three are set. Brackets anywhere else print as typed.

Text options:

- **Font**: Sans, Condensed, Serif or Monospace.
- **Size** in points. With **Shrink to fit** on, this is the largest size;
  longer values get smaller until they fit the box.
- **Wrap lines** breaks long text over several lines.
- Bold, italic, capitals, and white on black.
- Horizontal and vertical alignment inside the box.

### Preview

**Preview** fills the label in with a real object; **Fields** shows the
fields as typed. Pick the object type and search for an object under the
label. The first object of the type is used until you pick one.

## Templates through the API

Templates and logos are at `/api/plugins/labels/templates/` and
`/api/plugins/labels/logos/`. A template's `layout` is JSON:

```json
{
  "version": 1,
  "margin": 2,
  "elements": [
    {"id": "t1", "type": "text", "x": 2, "y": 2, "w": 30, "h": 6, "text": "{name}", "bold": true},
    {"id": "q1", "type": "qr", "x": 34, "y": 2, "w": 14, "h": 14}
  ]
}
```

Positions and sizes are millimetres from the top left corner; font sizes
are points. Missing keys get their defaults.
