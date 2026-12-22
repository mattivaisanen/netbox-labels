/*
 * Draws a label as SVG from a template and one object's data.
 *
 * Used by the print page, the template page and the editor, so a label
 * looks the same everywhere. Units are millimetres: the SVG's viewBox is
 * the label, and its width and height are set in mm, which the browser
 * prints at their true size.
 *
 *   NetBoxLabel.render(template, data, options) -> <svg>
 *
 *   template: {width, height, layout: {elements: [...]}, logo, qrLevel}
 *   data:     {texts: {"{name}": "edge-1", ...}, qr: "netbox.example.com/dcim/devices/1"}
 *             or null: texts print as typed, placeholders and all.
 *   options:  {editor: true} draws outlines where a logo or a QR code would
 *             go but has nothing to show.
 *
 * Needs qrcode.js (window.qrcode) for QR codes.
 */
(function () {
  'use strict';

  var SVG = 'http://www.w3.org/2000/svg';
  var PT = 0.3527778;          // one point in mm
  var LINE_HEIGHT = 1.15;      // line spacing, times the font size
  var MIN_SIZE = 2;            // smallest font size (pt) when shrinking to fit
  var INVERT_PAD = 0.6;        // inset of white-on-black text, mm

  var FONTS = {
    sans: '"Helvetica Neue", Helvetica, Arial, "Liberation Sans", sans-serif',
    condensed: '"Arial Narrow", "Roboto Condensed", "Liberation Sans Narrow", "Helvetica Neue", Arial, sans-serif',
    serif: 'Georgia, "Times New Roman", "Liberation Serif", serif',
    mono: '"DejaVu Sans Mono", Menlo, Consolas, "Liberation Mono", monospace'
  };

  function el(name, attrs, parent) {
    var node = document.createElementNS(SVG, name);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    if (parent) { parent.appendChild(node); }
    return node;
  }

  function round(value) { return Math.round(value * 1000) / 1000; }

  /* ---- Text ---------------------------------------------------------- */

  // Text widths are measured on a canvas with the same font the SVG uses.
  var canvas = document.createElement('canvas').getContext('2d');

  function fontCss(element, sizePx) {
    var stretch = element.font === 'condensed' ? 'condensed ' : '';
    return (element.italic ? 'italic ' : '') + (element.bold ? 'bold ' : '') + stretch +
      sizePx + 'px ' + (FONTS[element.font] || FONTS.sans);
  }

  // Width in mm of `text` at `size` pt.
  function measure(element, text, size) {
    canvas.font = fontCss(element, 100);
    return canvas.measureText(text).width / 100 * size * PT;
  }

  // Breaks `text` into lines no wider than `width` mm (words longer than
  // the box stay on a line of their own; fitting shrinks them).
  function wrap(element, text, size, width) {
    var lines = [];
    text.split('\n').forEach(function (paragraph) {
      var words = paragraph.split(/\s+/).filter(Boolean);
      if (!words.length) { lines.push(''); return; }
      var line = words.shift();
      words.forEach(function (word) {
        var candidate = line + ' ' + word;
        if (measure(element, candidate, size) <= width) {
          line = candidate;
        } else {
          lines.push(line);
          line = word;
        }
      });
      lines.push(line);
    });
    return lines;
  }

  // The lines and font size that fit the element's box.
  function fitText(element, text, width, height) {
    var size = element.size;
    var lines = element.wrap ? wrap(element, text, size, width) : text.split('\n');
    if (!element.fit) { return {lines: lines, size: size}; }

    function fits(candidate, candidateLines) {
      if (candidateLines.length * candidate * PT * LINE_HEIGHT > height + 0.01) { return false; }
      return candidateLines.every(function (line) { return measure(element, line, candidate) <= width + 0.01; });
    }

    // Shrink in quarter points until it fits, wrapping again at each size.
    while (size > MIN_SIZE && !fits(size, lines)) {
      size = Math.max(MIN_SIZE, size - 0.25);
      if (element.wrap) { lines = wrap(element, text, size, width); }
    }
    return {lines: lines, size: size};
  }

  function drawText(svg, element, text) {
    if (element.upper) { text = text.toUpperCase(); }
    var pad = element.invert ? INVERT_PAD : 0;
    var width = Math.max(element.w - 2 * pad, 0.1);
    var height = Math.max(element.h - 2 * pad, 0.1);
    var fitted = fitText(element, text, width, height);
    var sizeMm = fitted.size * PT;
    var lineHeight = sizeMm * LINE_HEIGHT;
    var block = fitted.lines.length * lineHeight;

    var group = el('g', {'data-id': element.id}, svg);
    if (element.invert) {
      el('rect', {x: element.x, y: element.y, width: element.w, height: element.h, fill: '#000'}, group);
    }

    var top = element.y + pad;
    if (element.valign === 'middle') { top += (height - block) / 2; }
    if (element.valign === 'bottom') { top += height - block; }

    var x = element.x + pad;
    var anchor = 'start';
    if (element.align === 'center') { x = element.x + element.w / 2; anchor = 'middle'; }
    if (element.align === 'right') { x = element.x + element.w - pad; anchor = 'end'; }

    var node = el('text', {
      x: round(x),
      'text-anchor': anchor,
      'font-family': FONTS[element.font] || FONTS.sans,
      'font-size': round(sizeMm),
      'font-weight': element.bold ? 'bold' : 'normal',
      'font-style': element.italic ? 'italic' : 'normal',
      fill: element.invert ? '#fff' : '#000'
    }, group);
    if (element.font === 'condensed') { node.setAttribute('font-stretch', 'condensed'); }
    fitted.lines.forEach(function (line, index) {
      // Each line sits in the middle of its line box: "central" baseline.
      var span = el('tspan', {
        x: round(x),
        y: round(top + index * lineHeight + lineHeight / 2),
        'dominant-baseline': 'central'
      }, node);
      span.textContent = line;
    });
  }

  /* ---- QR code ------------------------------------------------------- */

  function drawQr(svg, element, text, level, options) {
    var group = el('g', {'data-id': element.id}, svg);
    if (!text || typeof window.qrcode !== 'function') {
      if (options.editor) { placeholder(group, element, 'QR'); }
      return;
    }
    var code = window.qrcode(0, level || 'L');
    code.addData(text);
    code.make();
    var count = code.getModuleCount();
    var module = element.w / count;

    // One path, one rectangle per run of dark modules in a row: small, and
    // no hairline gaps between modules when printed.
    var path = [];
    for (var row = 0; row < count; row++) {
      var col = 0;
      while (col < count) {
        if (!code.isDark(row, col)) { col++; continue; }
        var start = col;
        while (col < count && code.isDark(row, col)) { col++; }
        path.push('M' + round(element.x + start * module) + ' ' + round(element.y + row * module) +
          'h' + round((col - start) * module) + 'v' + round(module) + 'h' + round(-(col - start) * module) + 'z');
      }
    }
    el('path', {d: path.join(''), fill: '#000', 'shape-rendering': 'crispEdges'}, group);
  }

  /* ---- Logo, lines and boxes ----------------------------------------- */

  var ASPECT = {
    left: 'xMin', center: 'xMid', right: 'xMax',
    top: 'YMin', middle: 'YMid', bottom: 'YMax'
  };

  function drawLogo(svg, element, logo, options) {
    var group = el('g', {'data-id': element.id}, svg);
    if (!logo) {
      if (options.editor) { placeholder(group, element, 'Logo'); }
      return;
    }
    var image = el('image', {
      x: element.x, y: element.y, width: element.w, height: element.h,
      preserveAspectRatio: (ASPECT[element.align] || 'xMid') + (ASPECT[element.valign] || 'YMid') + ' meet'
    }, group);
    image.setAttribute('href', logo);
  }

  // A dashed outline with a word in it, for the editor.
  function placeholder(group, element, word) {
    el('rect', {
      x: element.x, y: element.y, width: element.w, height: element.h,
      style: 'fill: var(--tblr-gray-500); fill-opacity: 0.1; stroke: var(--tblr-gray-400)', 'stroke-width': 0.25, 'stroke-dasharray': '1 0.8'
    }, group);
    var size = Math.min(element.h * 0.4, element.w / word.length * 1.4, 6);
    var label = el('text', {
      x: element.x + element.w / 2, y: element.y + element.h / 2, 'text-anchor': 'middle',
      'dominant-baseline': 'central', 'font-family': FONTS.sans, 'font-size': round(size),
      style: 'fill: var(--tblr-gray-500)'
    }, group);
    label.textContent = word;
  }

  function drawLine(svg, element) {
    el('rect', {'data-id': element.id, x: element.x, y: element.y, width: element.w, height: element.h, fill: '#000'}, svg);
  }

  function drawBox(svg, element) {
    // The stroke is drawn inside the element's box, so it never sticks out.
    var half = (element.stroke || 0.3) / 2;
    el('rect', {
      'data-id': element.id,
      x: element.x + half, y: element.y + half,
      width: Math.max(element.w - 2 * half, 0), height: Math.max(element.h - 2 * half, 0),
      rx: element.radius || 0, fill: 'none', stroke: '#000', 'stroke-width': element.stroke || 0.3
    }, svg);
  }

  /* ---- The label ------------------------------------------------------ */

  var uid = 0;

  function render(template, data, options) {
    options = options || {};
    var width = Number(template.width), height = Number(template.height);
    var svg = el('svg', {
      xmlns: SVG,
      viewBox: '0 0 ' + width + ' ' + height,
      width: width + 'mm',
      height: height + 'mm',
      class: 'netbox-label'
    });
    // Anything outside the label is cut off, as it would be on paper.
    var clip = 'nbl-clip-' + (++uid);
    var defs = el('defs', {}, svg);
    el('rect', {width: width, height: height}, el('clipPath', {id: clip}, defs));
    el('rect', {width: width, height: height, fill: '#fff'}, svg);
    var body = el('g', {'clip-path': 'url(#' + clip + ')'}, svg);

    var texts = (data && data.texts) || null;
    ((template.layout || {}).elements || []).forEach(function (element) {
      switch (element.type) {
        case 'text':
          var text = texts ? texts[element.text] : element.text;
          if (text === undefined) { text = element.text; }
          // A text whose fields are all empty is left out, box and all.
          if (text.trim()) { drawText(body, element, text); }
          break;
        case 'qr':
          drawQr(body, element, data ? data.qr : (options.sampleQr || ''), template.qrLevel, options);
          break;
        case 'logo':
          drawLogo(body, element, template.logo, options);
          break;
        case 'line':
          drawLine(body, element);
          break;
        case 'box':
          drawBox(body, element);
          break;
      }
    });
    return svg;
  }

  window.NetBoxLabel = {render: render, FONTS: FONTS, PT: PT};
})();
