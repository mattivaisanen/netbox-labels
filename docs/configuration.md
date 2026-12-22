# Configuration

Settings go in `PLUGINS_CONFIG['netbox_labels']` in `configuration.py`.
Every setting is optional.

Superusers can also change the QR code and print button settings in
NetBox, under **Labels → Settings**. A value saved there overrides
`configuration.py` until **Use configuration.py** is pressed next to it.
Changes apply at once, without a restart. Each setting shows where its
value comes from: *Default*, *From configuration.py* or *Saved here*.
Changes made there are in NetBox's change log.

A wrong value in `configuration.py` gives a warning in `manage.py` commands,
such as `migrate`, and a usable value takes its place.

| Setting | Default | Meaning |
|---|---|---|
| `netbox_url` | `''` | NetBox's address as people reach it. QR codes link to it. Empty: the address the print page was opened with, which is wrong behind some proxies. |
| `qr_strip_scheme` | `True` | Leave `https://` and `http://` out of the QR code. |
| `qr_strip_www` | `True` | Leave a leading `www.` out of the QR code. |
| `qr_strip_trailing_slash` | `True` | Leave the last `/` out. NetBox adds it back with a redirect. |
| `qr_error_correction` | `'L'` | `L`, `M`, `Q` or `H`. Higher levels survive more damage but make denser codes. |
| `button_models` | `[]` | Object types (`app_label.model`) that get the print buttons. Empty: every type some template is for. |
| `max_logo_kb` | `512` | Largest logo accepted, in kilobytes, in the web form and the API. `configuration.py` only. |

## How short is the QR code?

A QR code holds its text in a grid of dots. The shorter the text, the
fewer and larger the dots, and the easier a phone reads it from a small
label. With the defaults, a link such as

```
https://www.netbox.example.com/dcim/racks/31/
```

is encoded as

```
netbox.example.com/dcim/racks/31
```

Phone cameras and scanner apps open such text as a web address and use
HTTPS if the server redirects to it. If a scanner in use does not, set
`qr_strip_scheme` to `False`.

For the shortest possible codes, point a short host name (a DNS alias that
reaches the same NetBox) at NetBox and use it as `netbox_url`, for
example `https://nb.example.com`. Add it to `ALLOWED_HOSTS`.

## Fonts

Labels use the fonts installed on the computer that prints them: a
Helvetica or Arial style for *Sans*, Arial Narrow or Roboto Condensed for
*Condensed*, Georgia or Times for *Serif*, and a monospace font for
*Monospace*. The editor measures text with the same fonts, so what it shows
is what prints on that computer.
