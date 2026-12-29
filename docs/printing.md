# Printing

## One object

On the object's page, press **Print Label**. With several templates for
the object's type it opens a menu. The print page opens in a new tab.

## Many objects

Above an object list, tick the rows, then pick a template under **Print
Labels**. Up to 500 labels print in one go. With more rows ticked, the print
page shows the first 500 and says so.

## All objects that match

**Labels → Bulk Print** prints a label for every object that matches a few
filters, such as every rack at one site.

1. Select the **Object type**: devices, racks, cables, or any other type that
   has a label template. The page then shows the filters for that type.
2. Fill in the filters you need. Blank filters are ignored.
3. Press **Show Labels**. The print page opens with every match, up to 500 at
   a time.

If the type has no label template yet, the page links to a new template with
the object type already filled in.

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
