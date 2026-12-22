# Printing

## One object

On the object's page, press **Print label**. With several templates for
the object's type it opens a menu. The print page opens in a new tab.

## Many objects

Above an object list, tick the rows, then pick a template under **Print
labels**. Up to 500 labels print in one go. With more rows ticked, the print
page shows the first 500 and says so.

## All devices of a kind

**Labels → Bulk Print** prints a label for every device that matches a few
choices, such as every switch at one site. Pick a site, location or rack,
and a role, device type, status, tenant or tag, then press **Show labels**.
Empty fields don't filter. The print page opens with every matching device;
up to 500 at a time.

## The print page

The page shows the labels enlarged, with a tab for each template of the
object type. Pick a template, set the number of copies, then press
**Print**. Only the labels are printed, not NetBox's menus.

Each label is one page of exactly the label's size. In the print dialog:

- Pick the label printer, and in its settings the same label size.
- Set margins to **None** and scale to **100 %** (or *Actual size*).
- Turn off headers and footers.

To keep a file, choose *Save as PDF* as the printer, or use **Download
SVG** (below).

## Downloading as SVG

**Download SVG** on the print page saves the labels as SVG files, for
printer software, a vector editor or a document. One object gives one
`.svg` file; several give a `.zip` with one file per object, named after
it. Copies are left out. The template page has the same button for its
preview.

The files are true to size in millimetres, and logos and QR codes are
inside them. Texts stay text: open the file on a computer with the same
fonts as the browser that made it, or texts may come out wider or
narrower than on screen.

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
