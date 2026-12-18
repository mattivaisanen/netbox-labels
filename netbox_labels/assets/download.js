/*
 * Saves labels drawn by label.js as SVG files.
 *
 *   NetBoxLabelDownload.svg(svg, name)      saves one label as name.svg
 *   NetBoxLabelDownload.zip(files, name)    saves [{name, svg}, ...] as name.zip,
 *                                           one .svg per label
 *
 * The files stand on their own: logos are already data: URIs and QR codes
 * are paths. Texts stay text, so a program opening the file needs the
 * fonts the label uses (see FONTS in label.js) to show it as on screen.
 *
 * The ZIP is written here, uncompressed, so the plugin needs no library.
 */
(function () {
  'use strict';

  /* ---- Files ---------------------------------------------------------- */

  // A file name without characters that file systems refuse.
  function fileName(name, fallback) {
    var clean = String(name || '').replace(/[\\/:*?"<>|\x00-\x1f]+/g, '-').replace(/\s+/g, ' ').trim();
    return clean.slice(0, 120) || fallback;
  }

  // The label as a standalone SVG document.
  function serialize(svg) {
    var copy = svg.cloneNode(true);
    // Only used on the page: the editor's element ids and the page's class.
    copy.removeAttribute('class');
    Array.prototype.forEach.call(copy.querySelectorAll('[data-id]'), function (node) {
      node.removeAttribute('data-id');
    });
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(copy) + '\n';
  }

  function save(blob, name) {
    var link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    // Give the browser a moment to start the download before freeing it.
    setTimeout(function () { URL.revokeObjectURL(link.href); }, 1000);
  }

  /* ---- ZIP (stored, no compression) ----------------------------------- */

  var CRC_TABLE = (function () {
    var table = new Uint32Array(256);
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) { c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; }
      table[n] = c >>> 0;
    }
    return table;
  })();

  function crc32(bytes) {
    var crc = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) { crc = CRC_TABLE[(crc ^ bytes[i]) & 0xFF] ^ (crc >>> 8); }
    return (crc ^ 0xFFFFFFFF) >>> 0;
  }

  // Little-endian header fields: [[value, bytes], ...] -> Uint8Array.
  function fields(list) {
    var size = list.reduce(function (sum, field) { return sum + field[1]; }, 0);
    var out = new Uint8Array(size), at = 0;
    list.forEach(function (field) {
      for (var i = 0; i < field[1]; i++) { out[at++] = (field[0] >>> (8 * i)) & 0xFF; }
    });
    return out;
  }

  // files: [{name, data: Uint8Array}] -> Blob of a ZIP archive.
  function zipBlob(files) {
    var encoder = new TextEncoder();
    var now = new Date();
    var time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
    var date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
    var UTF8 = 0x0800;  // flag: names are UTF-8

    var parts = [], central = [], offset = 0;
    files.forEach(function (file) {
      var name = encoder.encode(file.name);
      var crc = crc32(file.data), size = file.data.length;
      var local = fields([
        [0x04034B50, 4], [20, 2], [UTF8, 2], [0, 2], [time, 2], [date, 2],
        [crc, 4], [size, 4], [size, 4], [name.length, 2], [0, 2]
      ]);
      parts.push(local, name, file.data);
      central.push(fields([
        [0x02014B50, 4], [20, 2], [20, 2], [UTF8, 2], [0, 2], [time, 2], [date, 2],
        [crc, 4], [size, 4], [size, 4], [name.length, 2], [0, 2], [0, 2], [0, 2], [0, 2], [0, 4],
        [offset, 4]
      ]), name);
      offset += local.length + name.length + size;
    });
    var centralSize = central.reduce(function (sum, part) { return sum + part.length; }, 0);
    var end = fields([
      [0x06054B50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2],
      [centralSize, 4], [offset, 4], [0, 2]
    ]);
    return new Blob(parts.concat(central, [end]), {type: 'application/zip'});
  }

  /* ---- Public --------------------------------------------------------- */

  function downloadSvg(svg, name) {
    save(new Blob([serialize(svg)], {type: 'image/svg+xml'}), fileName(name, 'label') + '.svg');
  }

  function downloadZip(files, name) {
    var encoder = new TextEncoder();
    var used = {};
    var entries = files.map(function (file) {
      // Two objects with the same name get "name.svg" and "name-2.svg".
      var base = fileName(file.name, 'label'), unique = base, count = 1;
      while (used[unique.toLowerCase()]) { unique = base + '-' + (++count); }
      used[unique.toLowerCase()] = true;
      return {name: unique + '.svg', data: encoder.encode(serialize(file.svg))};
    });
    save(zipBlob(entries), fileName(name, 'labels') + '.zip');
  }

  window.NetBoxLabelDownload = {svg: downloadSvg, zip: downloadZip, serialize: serialize};
})();
