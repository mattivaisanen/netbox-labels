# Printing

## One object

On the object's page, press **Print label**. With several templates for
the object's type it opens a menu. The print page opens in a new tab.

## Many objects

Above an object list, tick the rows, then pick a template under **Print
labels**. Up to 500 labels print in one go; filter the list to narrow it
down.

## New devices

**Labels → Bulk Add Devices** adds many devices of one type in one go and
opens the print page for them, so new hardware can be labelled as it is
racked. It needs the permission to add devices.

- **Names** take a range in brackets, which makes one device per value.
  Numbers keep their leading zeros, and several ranges multiply:
  `edge-[1-2][a-b]` makes `edge-1a`, `edge-1b`, `edge-2a` and `edge-2b`.
- Device type, role, status, site and the other fields are the same for
  every device. A rack is set without a position.
- **Serial numbers** and **asset tags** are optional, one per line in the
  order of the names. When given, there must be one for every device.
- **Print labels with** picks a template for devices. Leave it empty to go
  to the device list instead.

Up to 500 devices are added at once. If any device can't be saved, for
example because its name is taken at the site, none are added and the form
says which one failed.

## The print page

The page shows the labels enlarged, with a tab for each template of the
object type. Pick a template, set the number of copies, then press
**Print**. Only the labels are printed, not NetBox's menus.

Each label is one page of exactly the label's size. In the print dialog:

- Pick the label printer, and in its settings the same label size.
- Set margins to **None** and scale to **100 %** (or *Actual size*).
- Turn off headers and footers.

To keep a file, choose *Save as PDF* as the printer.

### Printing on sheets

Sheets of labels (A4 or Letter) are not laid out yet. Until then, print to
a PDF and use the printer software's *multiple pages per sheet* option, or
a label printer.

## Tips

- Keep 1 to 2 mm of white around a QR code. Scanners need it to find the
  code.
- Thermal printers print black only: avoid thin grey lines and use
  SVG or black-and-white logos.
- A QR code of at least 10 mm scans reliably with phones. Lower the
  error correction (see [Configuration](configuration.md)) for smaller
  codes.
