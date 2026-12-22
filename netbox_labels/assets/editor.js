/*
 * The visual label editor on the label template form.
 *
 * Keeps the form's hidden layout, width and height inputs up to date; the
 * form's Save button stores them. Everything is in millimetres; `scale`
 * converts to screen pixels.
 *
 * Mouse: drag to move, drag a handle to resize (Shift keeps the shape),
 * drag on empty space to select several, Shift+click to add to the
 * selection, Alt while dragging turns snapping off.
 * Keys: arrows nudge 0.5 mm (Shift: 5 mm), Delete removes, Ctrl+D
 * duplicates, Ctrl+A selects all, Ctrl+Z / Ctrl+Shift+Z undo and redo,
 * Escape clears the selection.
 *
 * Needs label.js (NetBoxLabel) and qrcode.js.
 */
(function () {
  'use strict';

  var MM = 96 / 25.4;          // CSS pixels per millimetre at 100 % zoom
  var SNAP_PX = 6;             // snapping distance on screen
  var GRID = 0.5;              // grid step, mm
  var MIN_ELEMENT = 1;         // smallest element side, mm
  var HISTORY = 100;           // undo steps kept

  // Label shapes offered in the toolbar; height follows from the width.
  var RATIOS = [[1, 1], [3, 2], [2, 1], [3, 1], [4, 1], [5, 1]];
  // Common label stock, width x height in mm.
  var STOCK = [
    ['62 × 29 mm', 62, 29], ['62 × 100 mm', 62, 100], ['29 × 90 mm', 29, 90], ['38 × 90 mm', 38, 90],
    ['50 × 25 mm', 50, 25], ['57 × 32 mm', 57, 32], ['89 × 36 mm', 89, 36], ['54 × 25 mm', 54, 25],
    ['2 × 1 in', 50.8, 25.4], ['3 × 1 in', 76.2, 25.4], ['4 × 2 in', 101.6, 50.8], ['4 × 6 in', 101.6, 152.4]
  ];

  // Defaults of new elements; keys match layout.py.
  var DEFAULTS = {
    text: {text: '{name}', font: 'sans', size: 12, bold: false, italic: false, upper: false, align: 'left',
      valign: 'middle', wrap: false, fit: true, invert: false},
    qr: {},
    logo: {align: 'center', valign: 'middle'},
    line: {},
    box: {stroke: 0.3, radius: 0}
  };

  var TYPE_NAMES = {text: 'Text', qr: 'QR code', logo: 'Logo', line: 'Line', box: 'Box'};
  var TYPE_ICONS = {text: 'mdi-format-text', qr: 'mdi-qrcode', logo: 'mdi-image-outline', line: 'mdi-minus', box: 'mdi-square-outline'};
  var SAMPLE_QR = 'netbox.example.com/dcim/devices/1';

  /* ---- Small helpers -------------------------------------------------- */

  // Translations of the editor's texts, by their English text (editor_text.py).
  var strings = {};

  // The text in the user's language, with {name} replaced by values.name.
  function t(text, values) {
    return (strings[text] || text).replace(/\{(\w+)\}/g, function (all, name) {
      return values && name in values ? values[name] : all;
    });
  }

  function h(tag, attrs, children) {
    var node = document.createElement(tag);
    // The editor's own controls sit inside NetBox's form but are not part of
    // it: they neither get submitted nor block Save with browser validation.
    if (/^(input|select|textarea)$/.test(tag)) { node.setAttribute('form', 'nbl-detached'); }
    Object.keys(attrs || {}).forEach(function (key) {
      var value = attrs[key];
      if (key === 'class') { node.className = value; }
      else if (key === 'text') { node.textContent = value; }
      else if (key.slice(0, 2) === 'on') { node.addEventListener(key.slice(2), value); }
      else if (value === true) { node.setAttribute(key, ''); }
      else if (value !== false && value !== null && value !== undefined) { node.setAttribute(key, value); }
    });
    (children || []).forEach(function (child) {
      if (child) { node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child); }
    });
    return node;
  }

  function icon(name) { return h('i', {class: 'mdi ' + name}); }

  function button(iconName, title, onclick, extra) {
    return h('button', {type: 'button', class: 'btn btn-sm btn-ghost-secondary nbl-btn ' + (extra || ''),
      title: title, 'aria-label': title, onclick: onclick}, [icon(iconName)]);
  }

  function r2(value) { return Math.round(value * 100) / 100; }
  function clone(value) { return JSON.parse(JSON.stringify(value)); }

  function newId(elements) {
    var id;
    do { id = Math.random().toString(36).slice(2, 7); }
    while (elements.some(function (element) { return element.id === id; }));
    return id;
  }

  /* ---- The editor ----------------------------------------------------- */

  function Editor(root, config) {
    this.root = root;
    this.config = config;
    strings = config.strings || {};
    this.form = {
      layout: document.getElementById('id_layout'),
      width: document.getElementById('id_width'),
      height: document.getElementById('id_height'),
      logo: document.getElementById('id_logo'),
      types: document.getElementById('id_object_types')
    };

    var start = config.initial || {};
    var layout = start.layout && start.layout.elements ? start.layout : {elements: []};
    this.state = {
      width: Number(this.form.width.value || start.width || 50),
      height: Number(this.form.height.value || start.height || 25),
      margin: layout.margin === undefined ? 2 : Number(layout.margin),
      elements: clone(layout.elements)
    };
    // A form sent back with errors keeps what was being edited.
    if (this.form.layout.value) {
      try {
        var posted = JSON.parse(this.form.layout.value);
        if (posted && posted.elements) {
          this.state.elements = posted.elements;
          if (posted.margin !== undefined) { this.state.margin = Number(posted.margin); }
        }
      } catch (error) { /* keep the stored layout */ }
    }

    this.selection = [];
    this.undoStack = [];
    this.redoStack = [];
    this.zoom = null;           // null: fit to the available width
    this.snap = true;
    this.showGrid = false;
    this.mode = 'preview';      // 'preview' (an object's data) or 'fields' (placeholders)
    this.preview = {type: '', pk: '', data: null, suggestions: [], blocked: [], key: ''};
    this.logo = start.logo || null;

    this.build();
    this.bindForm();
    this.bindKeys();
    this.pickPreviewType();
    this.render();
    this.syncForm();
  }

  Editor.prototype.selected = function () {
    var ids = this.selection;
    return this.state.elements.filter(function (element) { return ids.indexOf(element.id) !== -1; });
  };

  Editor.prototype.find = function (id) {
    return this.state.elements.filter(function (element) { return element.id === id; })[0];
  };

  /* ---- History -------------------------------------------------------- */

  // Call before a change: remembers the state the change starts from.
  Editor.prototype.remember = function () {
    this.undoStack.push(JSON.stringify(this.state));
    if (this.undoStack.length > HISTORY) { this.undoStack.shift(); }
    this.redoStack = [];
  };

  Editor.prototype.undo = function () {
    if (!this.undoStack.length) { return; }
    this.redoStack.push(JSON.stringify(this.state));
    this.restore(this.undoStack.pop());
  };

  Editor.prototype.redo = function () {
    if (!this.redoStack.length) { return; }
    this.undoStack.push(JSON.stringify(this.state));
    this.restore(this.redoStack.pop());
  };

  Editor.prototype.restore = function (json) {
    this.state = JSON.parse(json);
    var self = this;
    this.selection = this.selection.filter(function (id) { return self.find(id); });
    this.changed(true);
  };

  /* ---- Building the UI ------------------------------------------------ */

  Editor.prototype.build = function () {
    var self = this;
    this.root.innerHTML = '';

    // Toolbar: add, arrange, label size, view.
    this.ratioButtons = h('div', {class: 'btn-group nbl-ratios', role: 'group'});
    RATIOS.forEach(function (ratio) {
      self.ratioButtons.appendChild(h('button', {
        type: 'button', class: 'btn btn-sm btn-outline-secondary', 'data-ratio': ratio[0] / ratio[1],
        title: t('Change the label to {ratio} and keep its width', {ratio: ratio[0] + ':' + ratio[1]}),
        text: ratio[0] + ':' + ratio[1], onclick: function () { self.setRatio(ratio[0] / ratio[1]); }
      }));
    });
    this.widthInput = h('input', {type: 'number', class: 'form-control form-control-sm nbl-num', min: 5, max: 500,
      step: 0.5, title: t('Label width (mm)'), onchange: function () { self.setSize(Number(this.value), self.state.height); }});
    this.heightInput = h('input', {type: 'number', class: 'form-control form-control-sm nbl-num', min: 5, max: 500,
      step: 0.5, title: t('Label height (mm)'), onchange: function () { self.setSize(self.state.width, Number(this.value)); }});
    this.marginInput = h('input', {type: 'number', class: 'form-control form-control-sm nbl-num', min: 0, max: 20,
      step: 0.5, title: t('Margin (mm). Elements snap to the dashed line'), onchange: function () {
        self.remember(); self.state.margin = Math.max(0, Number(this.value) || 0); self.changed(true);
      }});
    var stock = h('select', {class: 'form-select form-select-sm nbl-stock', title: t('Common label sizes'), onchange: function () {
      var picked = STOCK[Number(this.value)];
      if (picked) { self.setSize(picked[1], picked[2]); }
      this.value = '';
    }}, [h('option', {value: '', text: t('Standard sizes…')})].concat(STOCK.map(function (item, index) {
      return h('option', {value: index, text: item[0]});
    })));

    this.zoomLabel = h('span', {class: 'nbl-zoom-label'});
    this.snapButton = button('mdi-magnet', t('Snap to edges, centers and other elements (hold Alt while dragging to turn this off)'),
      function () { self.snap = !self.snap; self.renderToolbarState(); }, 'nbl-toggle');
    this.gridButton = button('mdi-grid', t('Show a 1 mm grid and snap to 0.5 mm'),
      function () { self.showGrid = !self.showGrid; self.render(); }, 'nbl-toggle');
    this.undoButton = button('mdi-undo', t('Undo (Ctrl+Z)'), function () { self.undo(); });
    this.redoButton = button('mdi-redo', t('Redo (Ctrl+Shift+Z)'), function () { self.redo(); });

    var toolbar = h('div', {class: 'nbl-toolbar'}, [
      h('div', {class: 'nbl-group'}, [
        h('span', {class: 'nbl-group-label', text: t('Add')}),
        this.addButton('text'), this.addButton('qr'), this.addButton('logo'), this.addButton('line'), this.addButton('box')
      ]),
      h('div', {class: 'nbl-group'}, [
        h('span', {class: 'nbl-group-label', text: t('Align')}),
        button('mdi-format-horizontal-align-left', t('Align left edges'), function () { self.align('left'); }),
        button('mdi-format-horizontal-align-center', t('Align horizontal centers'), function () { self.align('hcenter'); }),
        button('mdi-format-horizontal-align-right', t('Align right edges'), function () { self.align('right'); }),
        button('mdi-format-vertical-align-top', t('Align top edges'), function () { self.align('top'); }),
        button('mdi-format-vertical-align-center', t('Align vertical centers'), function () { self.align('vcenter'); }),
        button('mdi-format-vertical-align-bottom', t('Align bottom edges'), function () { self.align('bottom'); }),
        button('mdi-distribute-horizontal-center', t('Distribute horizontally'), function () { self.distribute('x'); }),
        button('mdi-distribute-vertical-center', t('Distribute vertically'), function () { self.distribute('y'); }),
        button('mdi-arrow-expand-horizontal', t('Make the same width'), function () { self.sameSize('w'); }),
        button('mdi-arrow-expand-vertical', t('Make the same height'), function () { self.sameSize('h'); })
      ]),
      h('div', {class: 'nbl-group'}, [
        h('span', {class: 'nbl-group-label', text: t('Label')}),
        this.ratioButtons,
        this.widthInput, h('span', {class: 'nbl-times', text: '×'}), this.heightInput, h('span', {class: 'nbl-unit', text: 'mm'}),
        button('mdi-phone-rotate-landscape', t('Swap width and height'), function () { self.setSize(self.state.height, self.state.width); }),
        stock,
        h('span', {class: 'nbl-group-label ms-2', text: t('Margin')}), this.marginInput
      ]),
      h('div', {class: 'nbl-group ms-auto'}, [
        this.undoButton, this.redoButton, this.snapButton, this.gridButton,
        button('mdi-magnify-minus-outline', t('Zoom out'), function () { self.setZoom(self.scale() / MM / 1.25); }),
        this.zoomLabel,
        button('mdi-magnify-plus-outline', t('Zoom in'), function () { self.setZoom(self.scale() / MM * 1.25); }),
        button('mdi-fit-to-screen-outline', t('Fit to window'), function () { self.setZoom(null); })
      ])
    ]);

    // The canvas: rulers and the label with its overlay of handles.
    this.svgHolder = h('div', {class: 'nbl-svg'});
    this.overlay = h('div', {class: 'nbl-overlay'});
    this.stage = h('div', {class: 'nbl-stage'}, [this.svgHolder, this.overlay]);
    this.rulerTop = h('canvas', {class: 'nbl-ruler nbl-ruler-top'});
    this.rulerLeft = h('canvas', {class: 'nbl-ruler nbl-ruler-left'});
    this.canvasArea = h('div', {class: 'nbl-canvas'}, [
      h('div', {class: 'nbl-canvas-inner'}, [this.rulerTop, this.rulerLeft, this.stage])
    ]);
    this.sizeNote = h('div', {class: 'nbl-size-note'});

    // Preview bar under the canvas.
    this.typeSelect = h('select', {class: 'form-select form-select-sm', title: t('Object type to preview with'),
      onchange: function () { self.preview.type = this.value; self.preview.pk = ''; self.fetchPreview(true); }});
    this.objectSearch = h('input', {type: 'search', class: 'form-control form-control-sm', placeholder: t('Select an object to preview…'),
      oninput: function () { self.searchObjects(this.value); }, onfocus: function () { self.searchObjects(this.value); }});
    this.objectResults = h('div', {class: 'nbl-results dropdown-menu'});
    this.modeButtons = h('div', {class: 'btn-group', role: 'group'}, [
      h('button', {type: 'button', class: 'btn btn-sm btn-outline-secondary', 'data-mode': 'preview', text: t('Preview'),
        title: t('Show the label with the values of an object'), onclick: function () { self.mode = 'preview'; self.render(); }}),
      h('button', {type: 'button', class: 'btn btn-sm btn-outline-secondary', 'data-mode': 'fields', text: t('Fields'),
        title: t('Show the field names instead of the values'), onclick: function () { self.mode = 'fields'; self.render(); }})
    ]);
    this.previewName = h('span', {class: 'nbl-preview-name text-secondary'});
    var previewBar = h('div', {class: 'nbl-previewbar'}, [
      this.modeButtons,
      h('div', {class: 'nbl-preview-type'}, [this.typeSelect]),
      h('div', {class: 'nbl-preview-search'}, [this.objectSearch, this.objectResults]),
      this.previewName
    ]);

    // Side panel: properties of the selection, then the element list.
    this.props = h('div', {class: 'nbl-props'});
    this.layers = h('div', {class: 'list-group list-group-flush nbl-layers'});
    var side = h('div', {class: 'nbl-side'}, [
      h('div', {class: 'card'}, [h('div', {class: 'card-header'}, [h('h3', {class: 'card-title', text: t('Properties')})]), this.props]),
      h('div', {class: 'card mt-3'}, [h('div', {class: 'card-header'}, [h('h3', {class: 'card-title', text: t('Elements')})]), this.layers])
    ]);

    this.root.appendChild(toolbar);
    this.root.appendChild(h('div', {class: 'nbl-body'}, [
      h('div', {class: 'nbl-main'}, [this.canvasArea, this.sizeNote, previewBar]),
      side
    ]));

    this.bindCanvas();
    window.addEventListener('resize', function () { if (self.zoom === null) { self.render(); } });
    document.addEventListener('click', function (event) {
      if (!self.objectResults.contains(event.target) && event.target !== self.objectSearch) {
        self.objectResults.classList.remove('show');
      }
    });
  };

  Editor.prototype.addButton = function (type) {
    var self = this;
    return h('button', {type: 'button', class: 'btn btn-sm btn-ghost-secondary nbl-btn', title: t('Add: {type}', {type: t(TYPE_NAMES[type])}),
      onclick: function () { self.add(type); }}, [icon(TYPE_ICONS[type]), h('span', {class: 'nbl-btn-text', text: t(TYPE_NAMES[type])})]);
  };

  /* ---- Keeping the form in step --------------------------------------- */

  Editor.prototype.bindForm = function () {
    var self = this;
    // The logo field is a NetBox API select; its value is a logo's ID.
    if (this.form.logo) {
      var update = function () {
        var value = self.form.logo.value;
        self.logo = self.logoImage(value);
        self.render();
      };
      this.form.logo.addEventListener('change', update);
      this.logo = this.logoImage(this.form.logo.value) || this.logo;
    }
    if (this.form.types) {
      this.form.types.addEventListener('change', function () { self.pickPreviewType(); });
    }
    // Ctrl+S saves, as in any editor.
    document.addEventListener('keydown', function (event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        var save = document.querySelector('button[name="_update"], button[name="_create"]');
        if (save) { save.click(); }
      }
    });
  };

  // The image of a logo by its ID: the template's own comes with the page,
  // others are loaded when picked.
  Editor.prototype.logoImage = function (id) {
    if (!id) { return null; }
    var initial = this.config.initial || {};
    if (initial.logo && id === this.config.initialLogo) { return initial.logo; }
    return this.config.urls.logo.replace('/0/', '/' + id + '/');
  };

  Editor.prototype.syncForm = function () {
    this.form.width.value = r2(this.state.width);
    this.form.height.value = r2(this.state.height);
    this.form.layout.value = JSON.stringify({version: 1, margin: this.state.margin, elements: this.state.elements});
  };

  // After every change: redraw, store in the form, refresh the preview.
  Editor.prototype.changed = function (full) {
    this.syncForm();
    if (full) { this.render(); } else { this.renderLabel(); this.renderOverlay(); this.renderPropsValues(); }
    this.fetchPreview(false);
  };

  /* ---- Editing operations --------------------------------------------- */

  Editor.prototype.add = function (type) {
    this.remember();
    var w = this.state.width, hgt = this.state.height, m = this.state.margin;
    var element = Object.assign({id: newId(this.state.elements), type: type}, clone(DEFAULTS[type]));
    var inner = Math.max(hgt - 2 * m, MIN_ELEMENT);
    if (type === 'qr') {
      var side = r2(Math.min(inner, w / 2));
      Object.assign(element, {x: r2(w - m - side), y: m, w: side, h: side});
    } else if (type === 'text') {
      Object.assign(element, {x: m, y: m, w: r2(Math.max(w / 2, 10)), h: r2(Math.min(inner, 8))});
    } else if (type === 'logo') {
      Object.assign(element, {x: m, y: m, w: r2(Math.min(w / 3, 20)), h: r2(Math.min(inner / 3, 8))});
    } else if (type === 'line') {
      Object.assign(element, {x: m, y: r2(hgt / 2), w: r2(w - 2 * m), h: 0.4});
    } else {
      Object.assign(element, {x: m, y: m, w: r2(w - 2 * m), h: r2(inner)});
    }
    this.state.elements.push(element);
    this.selection = [element.id];
    this.changed(true);
  };

  Editor.prototype.remove = function () {
    if (!this.selection.length) { return; }
    this.remember();
    var ids = this.selection;
    this.state.elements = this.state.elements.filter(function (element) { return ids.indexOf(element.id) === -1; });
    this.selection = [];
    this.changed(true);
  };

  Editor.prototype.duplicate = function () {
    var items = this.selected();
    if (!items.length) { return; }
    this.remember();
    var self = this;
    this.selection = items.map(function (item) {
      var copy = Object.assign(clone(item), {id: newId(self.state.elements), x: r2(item.x + 2), y: r2(item.y + 2)});
      self.state.elements.push(copy);
      return copy.id;
    });
    this.changed(true);
  };

  Editor.prototype.nudge = function (dx, dy) {
    var items = this.selected();
    if (!items.length) { return; }
    this.remember();
    items.forEach(function (item) { item.x = r2(item.x + dx); item.y = r2(item.y + dy); });
    this.changed(false);
  };

  // Moves an element up or down the stack (later elements print on top).
  Editor.prototype.reorder = function (id, step) {
    var list = this.state.elements;
    var index = list.findIndex(function (element) { return element.id === id; });
    var target = index + step;
    if (index < 0 || target < 0 || target >= list.length) { return; }
    this.remember();
    list.splice(target, 0, list.splice(index, 1)[0]);
    this.changed(true);
  };

  function bounds(items) {
    var left = Math.min.apply(null, items.map(function (i) { return i.x; }));
    var top = Math.min.apply(null, items.map(function (i) { return i.y; }));
    var right = Math.max.apply(null, items.map(function (i) { return i.x + i.w; }));
    var bottom = Math.max.apply(null, items.map(function (i) { return i.y + i.h; }));
    return {x: left, y: top, w: right - left, h: bottom - top};
  }

  // Aligns the selection to each other; one element aligns to the label
  // (inside the margin).
  Editor.prototype.align = function (how) {
    var items = this.selected();
    if (!items.length) { return; }
    this.remember();
    var m = this.state.margin;
    var box = items.length > 1 ? bounds(items)
      : {x: m, y: m, w: this.state.width - 2 * m, h: this.state.height - 2 * m};
    items.forEach(function (item) {
      if (how === 'left') { item.x = box.x; }
      if (how === 'right') { item.x = box.x + box.w - item.w; }
      if (how === 'hcenter') { item.x = box.x + (box.w - item.w) / 2; }
      if (how === 'top') { item.y = box.y; }
      if (how === 'bottom') { item.y = box.y + box.h - item.h; }
      if (how === 'vcenter') { item.y = box.y + (box.h - item.h) / 2; }
      item.x = r2(item.x); item.y = r2(item.y);
    });
    this.changed(false);
  };

  // Equal gaps between three or more elements.
  Editor.prototype.distribute = function (axis) {
    var items = this.selected();
    if (items.length < 3) { return; }
    this.remember();
    var size = axis === 'x' ? 'w' : 'h';
    items.sort(function (a, b) { return a[axis] - b[axis]; });
    var first = items[0], last = items[items.length - 1];
    var total = items.reduce(function (sum, item) { return sum + item[size]; }, 0);
    var gap = (last[axis] + last[size] - first[axis] - total) / (items.length - 1);
    var position = first[axis];
    items.forEach(function (item) { item[axis] = r2(position); position += item[size] + gap; });
    this.changed(false);
  };

  // The width or height of the first selected element for all of them.
  Editor.prototype.sameSize = function (size) {
    var items = this.selected();
    if (items.length < 2) { return; }
    this.remember();
    var value = this.find(this.selection[0])[size];
    items.forEach(function (item) {
      item[size] = value;
      if (item.type === 'qr') { item.w = item.h = value; }
    });
    this.changed(false);
  };

  Editor.prototype.setSize = function (width, height) {
    width = Math.min(Math.max(r2(width) || 5, 5), 500);
    height = Math.min(Math.max(r2(height) || 5, 5), 500);
    if (width === this.state.width && height === this.state.height) { this.renderToolbarState(); return; }
    this.remember();
    this.state.width = width;
    this.state.height = height;
    this.changed(true);
  };

  Editor.prototype.setRatio = function (ratio) {
    this.setSize(this.state.width, this.state.width / ratio);
  };

  Editor.prototype.setZoom = function (zoom) {
    this.zoom = zoom === null ? null : Math.min(Math.max(zoom, 0.25), 16);
    this.render();
  };

  // Pixels per millimetre on screen.
  Editor.prototype.scale = function () {
    if (this.zoom !== null) { return this.zoom * MM; }
    var available = Math.max(this.canvasArea.clientWidth - 90, 200);
    var fit = available / this.state.width;
    var tall = 460 / this.state.height;
    return Math.min(fit, tall, 16 * MM);
  };

  /* ---- Rendering ------------------------------------------------------ */

  Editor.prototype.template = function () {
    return {width: this.state.width, height: this.state.height, layout: {elements: this.state.elements},
      logo: this.logo, qrLevel: this.config.qrLevel};
  };

  Editor.prototype.render = function () {
    var s = this.scale();
    this.stage.style.width = this.state.width * s + 'px';
    this.stage.style.height = this.state.height * s + 'px';
    this.stage.classList.toggle('nbl-grid', this.showGrid);
    this.stage.style.backgroundSize = s + 'px ' + s + 'px';
    this.renderLabel();
    this.renderOverlay();
    this.renderRulers();
    this.renderToolbarState();
    this.renderLayers();
    this.renderProps();
  };

  Editor.prototype.renderLabel = function () {
    var data = this.mode === 'preview' ? this.preview.data : null;
    var svg = window.NetBoxLabel.render(this.template(), data, {editor: true, sampleQr: SAMPLE_QR});
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', '100%');
    this.svgHolder.innerHTML = '';
    this.svgHolder.appendChild(svg);
  };

  Editor.prototype.renderOverlay = function () {
    var self = this, s = this.scale();
    this.overlay.innerHTML = '';

    // The margin, as a dashed line.
    var m = this.state.margin;
    if (m > 0) {
      this.overlay.appendChild(h('div', {class: 'nbl-margin', style:
        'left:' + m * s + 'px;top:' + m * s + 'px;width:' + (this.state.width - 2 * m) * s + 'px;height:' +
        (this.state.height - 2 * m) * s + 'px'}));
    }

    this.state.elements.forEach(function (element) {
      var selected = self.selection.indexOf(element.id) !== -1;
      var box = h('div', {class: 'nbl-box' + (selected ? ' selected' : '') + ' nbl-type-' + element.type,
        'data-id': element.id, style: self.boxStyle(element, s)});
      if (selected && self.selection.length === 1) {
        ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'].forEach(function (dir) {
          box.appendChild(h('div', {class: 'nbl-handle nbl-handle-' + dir, 'data-handle': dir}));
        });
        box.appendChild(h('div', {class: 'nbl-dims', text: r2(element.w) + ' × ' + r2(element.h)}));
      }
      self.overlay.appendChild(box);
    });

    // Snap guides of the drag in progress.
    (this.guides || []).forEach(function (guide) {
      self.overlay.appendChild(h('div', {class: 'nbl-guide nbl-guide-' + guide.axis, style:
        guide.axis === 'x' ? 'left:' + guide.at * s + 'px' : 'top:' + guide.at * s + 'px'}));
    });
    if (this.marquee) {
      var q = this.marquee;
      this.overlay.appendChild(h('div', {class: 'nbl-marquee', style: 'left:' + q.x * s + 'px;top:' + q.y * s +
        'px;width:' + q.w * s + 'px;height:' + q.h * s + 'px'}));
    }

    this.sizeNote.textContent = r2(this.state.width) + ' × ' + r2(this.state.height) + ' mm' +
      (this.ratioText() ? ' · ' + this.ratioText() : '') + ' · ' + t('{count} elements', {count: this.state.elements.length});
  };

  Editor.prototype.boxStyle = function (element, s) {
    return 'left:' + element.x * s + 'px;top:' + element.y * s + 'px;width:' + element.w * s + 'px;height:' + element.h * s + 'px';
  };

  Editor.prototype.ratioText = function () {
    var ratio = this.state.width / this.state.height;
    for (var i = 0; i < RATIOS.length; i++) {
      var r = RATIOS[i];
      if (Math.abs(ratio - r[0] / r[1]) < 0.01) { return r[0] + ':' + r[1]; }
      if (Math.abs(ratio - r[1] / r[0]) < 0.01) { return r[1] + ':' + r[0]; }
    }
    return '';
  };

  Editor.prototype.renderRulers = function () {
    var s = this.scale(), ratio = window.devicePixelRatio || 1;
    var color = getComputedStyle(document.body).getPropertyValue('--tblr-secondary').trim();
    // Ticks every mm (every 5 mm when zoomed out), numbers every 10 mm.
    var draw = function (canvas, length, horizontal) {
      var size = 18, span = length * s + 1;
      canvas.width = (horizontal ? span : size) * ratio;
      canvas.height = (horizontal ? size : span) * ratio;
      canvas.style.width = (horizontal ? span : size) + 'px';
      canvas.style.height = (horizontal ? size : span) + 'px';
      var ctx = canvas.getContext('2d');
      ctx.scale(ratio, ratio);
      ctx.strokeStyle = color; ctx.fillStyle = color;
      ctx.font = '9px sans-serif';
      ctx.lineWidth = 1;
      var step = s >= 4 ? 1 : 5;
      for (var mm = 0; mm <= length + 0.001; mm += step) {
        var at = Math.round(mm * s) + 0.5;
        var tick = mm % 10 === 0 ? size : (mm % 5 === 0 ? size * 0.55 : size * 0.3);
        ctx.beginPath();
        if (horizontal) { ctx.moveTo(at, size); ctx.lineTo(at, size - tick); }
        else { ctx.moveTo(size, at); ctx.lineTo(size - tick, at); }
        ctx.stroke();
        if (mm % 10 === 0 && mm > 0 && s * 10 > 22) {
          if (horizontal) { ctx.fillText(String(mm), at + 2, 9); }
          else { ctx.fillText(String(mm), 1, at + 10); }
        }
      }
    };
    draw(this.rulerTop, this.state.width, true);
    draw(this.rulerLeft, this.state.height, false);
  };

  Editor.prototype.renderToolbarState = function () {
    var self = this;
    this.widthInput.value = r2(this.state.width);
    this.heightInput.value = r2(this.state.height);
    this.marginInput.value = this.state.margin;
    var ratio = this.state.width / this.state.height;
    Array.prototype.forEach.call(this.ratioButtons.children, function (btn) {
      btn.classList.toggle('active', Math.abs(Number(btn.dataset.ratio) - ratio) < 0.01);
    });
    this.snapButton.classList.toggle('active', this.snap);
    this.gridButton.classList.toggle('active', this.showGrid);
    this.undoButton.disabled = !this.undoStack.length;
    this.redoButton.disabled = !this.redoStack.length;
    this.zoomLabel.textContent = Math.round(this.scale() / MM * 100) + '%';
    Array.prototype.forEach.call(this.modeButtons.children, function (btn) {
      btn.classList.toggle('active', btn.dataset.mode === self.mode);
    });
  };

  Editor.prototype.renderLayers = function () {
    var self = this;
    this.layers.innerHTML = '';
    if (!this.state.elements.length) {
      this.layers.appendChild(h('div', {class: 'list-group-item text-secondary small', text: t('There are no elements yet. Add one from the toolbar.')}));
      return;
    }
    // Topmost first, as in drawing programs.
    this.state.elements.slice().reverse().forEach(function (element) {
      var selected = self.selection.indexOf(element.id) !== -1;
      var name = element.type === 'text' ? element.text.replace(/\n/g, ' ') : t(TYPE_NAMES[element.type]);
      self.layers.appendChild(h('div', {class: 'list-group-item list-group-item-action nbl-layer' + (selected ? ' active' : ''),
        onclick: function (event) { self.select(element.id, event.shiftKey); }}, [
        icon(TYPE_ICONS[element.type]),
        h('span', {class: 'nbl-layer-name', text: name || t('(empty)')}),
        h('span', {class: 'nbl-layer-actions'}, [
          button('mdi-arrow-up', t('Bring forward'), function (event) { event.stopPropagation(); self.reorder(element.id, 1); }),
          button('mdi-arrow-down', t('Send backward'), function (event) { event.stopPropagation(); self.reorder(element.id, -1); }),
          button('mdi-trash-can-outline', t('Delete'), function (event) {
            event.stopPropagation(); self.selection = [element.id]; self.remove();
          })
        ])
      ]));
    });
  };

  Editor.prototype.select = function (id, add) {
    if (add) {
      var index = this.selection.indexOf(id);
      if (index === -1) { this.selection.push(id); } else { this.selection.splice(index, 1); }
    } else {
      this.selection = [id];
    }
    this.renderOverlay();
    this.renderLayers();
    this.renderProps();
  };

  /* ---- Properties panel ----------------------------------------------- */

  // A labelled form row.
  function row(label, control, wide) {
    return h('div', {class: 'nbl-prop' + (wide ? ' nbl-prop-wide' : '')}, [h('label', {class: 'form-label', text: label}), control]);
  }

  Editor.prototype.renderProps = function () {
    var self = this;
    var items = this.selected();
    this.props.innerHTML = '';
    this.propInputs = {};

    if (!items.length) {
      this.props.appendChild(h('div', {class: 'text-secondary small'}, [
        h('p', {text: t('Select an element to edit it, or add a new one from the toolbar.')}),
        h('p', {class: 'mb-0', text: t('Drag an element to move it, or drag a corner to change its size. Elements snap to the edges and center of the label, to the margin and to each other. Hold Alt to turn this off. Shift-click to select several elements and align them.')})
      ]));
      return;
    }
    if (items.length > 1) {
      this.props.appendChild(h('p', {class: 'small text-secondary', text:
        t('{count} elements selected. Use Align in the toolbar to align them, or use the arrow keys to move them together.',
          {count: items.length})}));
      return;
    }

    var element = items[0];
    // Set one key of the element; geometry keys are numbers.
    // `typing`: the change is one keystroke of many; the undo step was
    // taken when the field got focus.
    var setter = function (key, parse, typing) {
      return function () {
        var value = parse ? parse(this) : this.value;
        if (value === element[key] || (typeof value === 'number' && isNaN(value))) { return; }
        if (!typing) { self.remember(); }
        element[key] = value;
        if (element.type === 'qr' && (key === 'w' || key === 'h')) { element.w = element.h = value; }
        self.changed(false);
        if (key === 'text') { self.renderLayers(); }
      };
    };
    var number = function (input) { return r2(Number(input.value)); };
    var checked = function (input) { return input.checked; };

    var numberInput = function (key, step, min) {
      var input = h('input', {type: 'number', class: 'form-control form-control-sm', step: step || 0.5, min: min,
        value: r2(element[key]), onchange: setter(key, number)});
      self.propInputs[key] = input;
      return input;
    };
    var title = h('div', {class: 'nbl-prop-title'}, [icon(TYPE_ICONS[element.type]), ' ' + t(TYPE_NAMES[element.type])]);
    this.props.appendChild(title);
    this.props.appendChild(h('div', {class: 'nbl-grid4'}, [
      row('X', numberInput('x')), row('Y', numberInput('y')),
      row(element.type === 'qr' ? t('Size') : t('W'), numberInput('w', 0.5, 0.1)),
      element.type === 'qr' ? null : row(t('H'), numberInput('h', 0.1, 0.1))
    ]));

    if (element.type === 'text') {
      var textarea = h('textarea', {class: 'form-control form-control-sm font-monospace', rows: 2, spellcheck: 'false'});
      textarea.value = element.text;
      textarea.addEventListener('focus', function () { self.remember(); });
      textarea.addEventListener('input', setter('text', null, true));
      var insert = h('select', {class: 'form-select form-select-sm', title: t('Insert a field at the cursor'), onchange: function () {
        if (!this.value) { return; }
        var token = '{' + this.value + '}';
        var at = textarea.selectionStart || textarea.value.length;
        textarea.value = textarea.value.slice(0, at) + token + textarea.value.slice(textarea.selectionEnd || at);
        textarea.dispatchEvent(new Event('input'));
        textarea.focus();
        this.value = '';
      }}, [h('option', {value: '', text: t('Insert field…')})].concat(
        (this.preview.suggestions.length ? this.preview.suggestions : ['name', 'description', 'object', 'type', 'url']).map(function (name) {
          return h('option', {value: name, text: '{' + name + '}'});
        })));
      this.blockedNote = h('p', {class: 'small text-warning mb-2'});
      this.props.appendChild(row(t('Text'), h('div', {}, [textarea, h('div', {class: 'mt-1'}, [insert])]), true));
      this.props.appendChild(this.blockedNote);
      this.renderBlocked();

      var font = h('select', {class: 'form-select form-select-sm', onchange: setter('font')},
        [['sans', 'Sans'], ['condensed', 'Condensed'], ['serif', 'Serif'], ['mono', 'Monospace']].map(function (option) {
          return h('option', {value: option[0], text: t(option[1]), selected: element.font === option[0]});
        }));
      this.props.appendChild(h('div', {class: 'nbl-grid2'}, [
        row(t('Font'), font),
        row(element.fit ? t('Max size (pt)') : t('Size (pt)'), numberInput('size', 0.5, 2))
      ]));

      var toggle = function (key, iconName, titleText) {
        return h('button', {type: 'button', class: 'btn btn-sm btn-outline-secondary' + (element[key] ? ' active' : ''),
          title: titleText, 'aria-pressed': element[key] ? 'true' : 'false', onclick: function () {
            self.remember(); element[key] = !element[key]; self.changed(true);
          }}, [icon(iconName)]);
      };
      var choice = function (key, value, iconName, titleText) {
        return h('button', {type: 'button', class: 'btn btn-sm btn-outline-secondary' + (element[key] === value ? ' active' : ''),
          title: titleText, onclick: function () { self.remember(); element[key] = value; self.changed(true); }}, [icon(iconName)]);
      };
      this.props.appendChild(row(t('Style'), h('div', {class: 'nbl-buttons'}, [
        h('div', {class: 'btn-group'}, [
          toggle('bold', 'mdi-format-bold', t('Bold')), toggle('italic', 'mdi-format-italic', t('Italic')),
          toggle('upper', 'mdi-format-letter-case-upper', t('Uppercase')), toggle('invert', 'mdi-invert-colors', t('White on black'))
        ]),
        h('div', {class: 'btn-group'}, [
          choice('align', 'left', 'mdi-format-align-left', t('Left')), choice('align', 'center', 'mdi-format-align-center', t('Center')),
          choice('align', 'right', 'mdi-format-align-right', t('Right'))
        ]),
        h('div', {class: 'btn-group'}, [
          choice('valign', 'top', 'mdi-format-align-top', t('Top')), choice('valign', 'middle', 'mdi-format-align-middle', t('Middle')),
          choice('valign', 'bottom', 'mdi-format-align-bottom', t('Bottom'))
        ])
      ]), true));

      var check = function (key, text, help) {
        var id = 'nbl-' + key;
        return h('div', {class: 'form-check', title: help}, [
          h('input', {type: 'checkbox', class: 'form-check-input', id: id, checked: !!element[key], onchange: function () {
            self.remember(); element[key] = this.checked; self.changed(true);
          }}),
          h('label', {class: 'form-check-label', for: id, text: text})
        ]);
      };
      this.props.appendChild(h('div', {class: 'nbl-checks'}, [
        check('fit', t('Shrink to fit'), t('Reduce the text size until the text fits in the box')),
        check('wrap', t('Wrap lines'), t('Continue long text on the next line'))
      ]));
      this.props.appendChild(h('p', {class: 'small text-secondary mt-2 mb-0', text:
        t('If all fields of a text are empty for an object, the text is not printed on its label.')}));
    }

    if (element.type === 'logo') {
      var place = function (key, options) {
        return h('select', {class: 'form-select form-select-sm', onchange: setter(key)}, options.map(function (option) {
          return h('option', {value: option[0], text: t(option[1]), selected: element[key] === option[0]});
        }));
      };
      this.props.appendChild(h('div', {class: 'nbl-grid2'}, [
        row(t('Horizontal'), place('align', [['left', 'Left'], ['center', 'Center'], ['right', 'Right']])),
        row(t('Vertical'), place('valign', [['top', 'Top'], ['middle', 'Middle'], ['bottom', 'Bottom']]))
      ]));
      this.props.appendChild(h('p', {class: 'small text-secondary mt-2 mb-0', text: this.logo
        ? t('Prints the logo of the template. The logo is scaled to fit and keeps its proportions.')
        : t('Select a logo in the Logo field above. Without a logo, this element is not printed.')}));
    }

    if (element.type === 'qr') {
      var shown = this.preview.data ? this.preview.data.qr : SAMPLE_QR;
      this.props.appendChild(h('p', {class: 'small text-secondary mt-2 mb-0'}, [
        t('Opens the object in NetBox:') + ' ', h('code', {text: shown}), h('br', {}),
        t('Leave 1–2 mm of empty space around the QR code, so that it is easy to scan.')
      ]));
    }

    if (element.type === 'box') {
      this.props.appendChild(h('div', {class: 'nbl-grid2'}, [
        row(t('Line (mm)'), numberInput('stroke', 0.1, 0.1)), row(t('Corners (mm)'), numberInput('radius', 0.5, 0))
      ]));
    }

    this.props.appendChild(h('div', {class: 'nbl-prop-actions'}, [
      h('button', {type: 'button', class: 'btn btn-sm btn-outline-secondary', onclick: function () { self.duplicate(); }},
        [icon('mdi-content-copy'), ' ' + t('Duplicate')]),
      h('button', {type: 'button', class: 'btn btn-sm btn-outline-danger', onclick: function () { self.remove(); }},
        [icon('mdi-trash-can-outline'), ' ' + t('Delete')])
    ]));
  };

  // Says so when the selected text has a field that never prints because of its name.
  Editor.prototype.renderBlocked = function () {
    var element = this.selected()[0];
    if (!this.blockedNote || !element || element.type !== 'text') { return; }
    var names = this.preview.blocked.map(function (name) { return '{' + name + '}'; })
      .filter(function (name) { return element.text.indexOf(name) !== -1; });
    this.blockedNote.textContent = names.length
      ? t('These fields are never printed, because their names look like passwords or keys: {fields}', {fields: names.join(', ')}) : '';
    this.blockedNote.hidden = !names.length;
  };

  // During a drag only the numbers change; rebuilding the panel would lose focus.
  Editor.prototype.renderPropsValues = function () {
    var items = this.selected();
    if (items.length !== 1 || !this.propInputs) { return; }
    var element = items[0], inputs = this.propInputs;
    Object.keys(inputs).forEach(function (key) {
      if (document.activeElement !== inputs[key]) { inputs[key].value = r2(element[key]); }
    });
  };

  /* ---- Mouse ---------------------------------------------------------- */

  Editor.prototype.point = function (event) {
    var rect = this.stage.getBoundingClientRect(), s = this.scale();
    return {x: (event.clientX - rect.left) / s, y: (event.clientY - rect.top) / s};
  };

  Editor.prototype.bindCanvas = function () {
    var self = this;

    this.canvasArea.addEventListener('pointerdown', function (event) {
      if (event.button !== 0) { return; }
      var handle = event.target.closest('.nbl-handle');
      var box = event.target.closest('.nbl-box');
      var p = self.point(event);
      if (handle && box) {
        self.startDrag('resize', p, handle.dataset.handle);
      } else if (box) {
        var id = box.dataset.id;
        if (event.shiftKey) { self.select(id, true); return; }
        if (self.selection.indexOf(id) === -1) { self.select(id, false); }
        self.startDrag('move', p);
      } else {
        if (!event.shiftKey) { self.selection = []; }
        self.drag = {mode: 'marquee', start: p, base: self.selection.slice()};
        self.renderOverlay(); self.renderLayers(); self.renderProps();
      }
      self.canvasArea.setPointerCapture(event.pointerId);
      event.preventDefault();
      self.root.focus({preventScroll: true});
    });

    this.canvasArea.addEventListener('pointermove', function (event) {
      if (!self.drag) { return; }
      var p = self.point(event);
      if (self.drag.mode === 'marquee') { self.dragMarquee(p); return; }
      var dx = p.x - self.drag.start.x, dy = p.y - self.drag.start.y;
      if (!self.drag.moved && Math.abs(dx) * self.scale() < 2 && Math.abs(dy) * self.scale() < 2) { return; }
      if (!self.drag.moved) { self.remember(); self.drag.moved = true; }
      var snapping = self.snap && !event.altKey;
      if (self.drag.mode === 'move') { self.dragMove(dx, dy, snapping); }
      else { self.dragResize(dx, dy, snapping, event.shiftKey); }
      self.renderLabel(); self.renderOverlay(); self.renderPropsValues();
    });

    var end = function () {
      if (!self.drag) { return; }
      var moved = self.drag.moved;
      self.drag = null;
      self.guides = [];
      self.marquee = null;
      if (moved) { self.changed(true); } else { self.renderOverlay(); }
    };
    this.canvasArea.addEventListener('pointerup', end);
    this.canvasArea.addEventListener('pointercancel', end);

    // Ctrl + wheel zooms.
    this.canvasArea.addEventListener('wheel', function (event) {
      if (!event.ctrlKey) { return; }
      event.preventDefault();
      self.setZoom(self.scale() / MM * (event.deltaY < 0 ? 1.1 : 1 / 1.1));
    }, {passive: false});

    // Double click on a text puts the cursor in its text box.
    this.canvasArea.addEventListener('dblclick', function () {
      var area = self.props.querySelector('textarea');
      if (area) { area.focus(); area.select(); }
    });
  };

  Editor.prototype.startDrag = function (mode, point, handle) {
    var originals = {};
    this.selected().forEach(function (item) { originals[item.id] = {x: item.x, y: item.y, w: item.w, h: item.h}; });
    this.drag = {mode: mode, start: point, handle: handle, originals: originals, moved: false};
  };

  // Where things snap to: the label's edges and centre, the margin, and
  // the edges and centres of the elements not being dragged.
  Editor.prototype.targets = function () {
    var W = this.state.width, H = this.state.height, m = this.state.margin, ids = this.selection;
    var xs = [0, W / 2, W], ys = [0, H / 2, H];
    if (m > 0) { xs.push(m, W - m); ys.push(m, H - m); }
    this.state.elements.forEach(function (element) {
      if (ids.indexOf(element.id) !== -1) { return; }
      xs.push(element.x, element.x + element.w / 2, element.x + element.w);
      ys.push(element.y, element.y + element.h / 2, element.y + element.h);
    });
    return {x: xs, y: ys};
  };

  // The smallest shift that puts one of `values` on one of `targets`, if
  // one is within reach.
  function nearest(values, targets, reach) {
    var best = null;
    values.forEach(function (value) {
      targets.forEach(function (target) {
        var delta = target - value;
        if (Math.abs(delta) <= reach && (best === null || Math.abs(delta) < Math.abs(best))) { best = delta; }
      });
    });
    return best;
  }

  // Guides for every target a value now sits on.
  function matches(values, targets, axis) {
    var found = [];
    values.forEach(function (value) {
      targets.forEach(function (target) {
        if (Math.abs(target - value) < 0.01 && !found.some(function (g) { return Math.abs(g.at - target) < 0.01; })) {
          found.push({axis: axis, at: target});
        }
      });
    });
    return found;
  }

  function toGrid(value) { return Math.round(value / GRID) * GRID; }

  Editor.prototype.dragMove = function (dx, dy, snapping) {
    var originals = this.drag.originals;
    var items = this.selected();
    var box = bounds(items.map(function (item) { return Object.assign({}, originals[item.id]); }));
    var x = box.x + dx, y = box.y + dy;
    this.guides = [];

    if (snapping) {
      var reach = SNAP_PX / this.scale(), targets = this.targets();
      var sx = nearest([x, x + box.w / 2, x + box.w], targets.x, reach);
      var sy = nearest([y, y + box.h / 2, y + box.h], targets.y, reach);
      x = sx !== null ? x + sx : (this.showGrid ? toGrid(x) : x);
      y = sy !== null ? y + sy : (this.showGrid ? toGrid(y) : y);
      this.guides = matches([x, x + box.w / 2, x + box.w], targets.x, 'x')
        .concat(matches([y, y + box.h / 2, y + box.h], targets.y, 'y'));
    }
    var shiftX = x - box.x, shiftY = y - box.y;
    items.forEach(function (item) {
      item.x = r2(originals[item.id].x + shiftX);
      item.y = r2(originals[item.id].y + shiftY);
    });
  };

  Editor.prototype.dragResize = function (dx, dy, snapping, keepShape) {
    var element = this.selected()[0];
    if (!element) { return; }
    var o = this.drag.originals[element.id], dir = this.drag.handle;
    var left = o.x, top = o.y, right = o.x + o.w, bottom = o.y + o.h;
    if (dir.indexOf('w') !== -1) { left += dx; }
    if (dir.indexOf('e') !== -1) { right += dx; }
    if (dir.indexOf('n') !== -1) { top += dy; }
    if (dir.indexOf('s') !== -1) { bottom += dy; }

    this.guides = [];
    if (snapping) {
      var reach = SNAP_PX / this.scale(), targets = this.targets();
      var snapEdge = function (value, list) {
        var delta = nearest([value], list, reach);
        return delta !== null ? value + delta : value;
      };
      if (dir.indexOf('w') !== -1) { left = snapEdge(left, targets.x); }
      if (dir.indexOf('e') !== -1) { right = snapEdge(right, targets.x); }
      if (dir.indexOf('n') !== -1) { top = snapEdge(top, targets.y); }
      if (dir.indexOf('s') !== -1) { bottom = snapEdge(bottom, targets.y); }
      this.guides = matches([left, right], targets.x, 'x').concat(matches([top, bottom], targets.y, 'y'));
    }

    var w = Math.max(right - left, MIN_ELEMENT), hgt = Math.max(bottom - top, MIN_ELEMENT);
    // QR codes stay square; Shift keeps any element's shape.
    if (element.type === 'qr' || keepShape) {
      var ratio = o.w / o.h;
      if (dir === 'n' || dir === 's') { w = hgt * ratio; }
      else if (dir === 'e' || dir === 'w') { hgt = w / ratio; }
      else if (w / hgt > ratio) { hgt = w / ratio; } else { w = hgt * ratio; }
    }
    if (dir.indexOf('w') !== -1) { left = o.x + o.w - w; }
    if (dir.indexOf('n') !== -1) { top = o.y + o.h - hgt; }
    element.x = r2(left); element.y = r2(top); element.w = r2(w); element.h = r2(hgt);
  };

  Editor.prototype.dragMarquee = function (p) {
    var start = this.drag.start;
    var q = {x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), w: Math.abs(p.x - start.x), h: Math.abs(p.y - start.y)};
    this.marquee = q;
    var hits = this.state.elements.filter(function (e) {
      return e.x < q.x + q.w && e.x + e.w > q.x && e.y < q.y + q.h && e.y + e.h > q.y;
    }).map(function (e) { return e.id; });
    var base = this.drag.base;
    this.selection = base.concat(hits.filter(function (id) { return base.indexOf(id) === -1; }));
    this.renderOverlay();
    this.renderLayers();
    this.renderProps();
  };

  /* ---- Keyboard ------------------------------------------------------- */

  Editor.prototype.bindKeys = function () {
    var self = this;
    this.root.setAttribute('tabindex', '-1');
    document.addEventListener('keydown', function (event) {
      var target = event.target;
      // Leave keys alone while typing in a field.
      if (target.closest('input, textarea, select, [contenteditable], .ts-wrapper') && target !== self.root) { return; }
      // Only while the editor is in view and in use.
      if (!self.root.contains(document.activeElement) && document.activeElement !== document.body) { return; }
      var ctrl = event.ctrlKey || event.metaKey, key = event.key;
      var step = event.shiftKey ? 5 : 0.5;
      var handled = true;
      if (key === 'ArrowLeft') { self.nudge(-step, 0); }
      else if (key === 'ArrowRight') { self.nudge(step, 0); }
      else if (key === 'ArrowUp') { self.nudge(0, -step); }
      else if (key === 'ArrowDown') { self.nudge(0, step); }
      else if (key === 'Delete' || key === 'Backspace') { self.remove(); }
      else if (key === 'Escape') { self.selection = []; self.render(); }
      else if (ctrl && key.toLowerCase() === 'z' && event.shiftKey) { self.redo(); }
      else if (ctrl && key.toLowerCase() === 'z') { self.undo(); }
      else if (ctrl && key.toLowerCase() === 'y') { self.redo(); }
      else if (ctrl && key.toLowerCase() === 'd') { self.duplicate(); }
      else if (ctrl && key.toLowerCase() === 'a') {
        self.selection = self.state.elements.map(function (e) { return e.id; }); self.render();
      }
      else { handled = false; }
      if (handled) { event.preventDefault(); }
    });
  };

  /* ---- Preview data --------------------------------------------------- */

  // The object types picked in the form, as "app.model"; the preview uses one.
  Editor.prototype.pickPreviewType = function () {
    var labels = this.config.objectTypeLabels, picked = [];
    if (this.form.types) {
      Array.prototype.forEach.call(this.form.types.selectedOptions || [], function (option) {
        if (labels[option.value]) { picked.push({value: labels[option.value], text: option.textContent.trim()}); }
      });
    }
    if (!picked.length) { picked.push({value: 'dcim.device', text: t('DCIM > Device')}); }
    var current = this.preview.type;
    this.typeSelect.innerHTML = '';
    var self = this;
    picked.forEach(function (option) {
      self.typeSelect.appendChild(h('option', {value: option.value, text: option.text}));
    });
    if (!picked.some(function (option) { return option.value === current; })) {
      this.preview.type = picked[0].value;
      this.preview.pk = '';
    }
    this.typeSelect.value = this.preview.type;
    this.fetchPreview(true);
  };

  Editor.prototype.fetchPreview = function (force) {
    var self = this;
    var texts = this.state.elements.filter(function (e) { return e.type === 'text'; }).map(function (e) { return e.text; });
    var key = this.preview.type + '|' + this.preview.pk + '|' + texts.slice().sort().join('\u0000');
    if (!force && key === this.preview.key) { return; }
    this.preview.key = key;
    clearTimeout(this.previewTimer);
    this.previewTimer = setTimeout(function () {
      var params = new URLSearchParams({object_type: self.preview.type});
      if (self.preview.pk) { params.append('pk', self.preview.pk); }
      texts.forEach(function (text) { params.append('text', text); });
      fetch(self.config.urls.preview + '?' + params.toString(), {credentials: 'same-origin'})
        .then(function (response) { return response.ok ? response.json() : null; })
        .then(function (result) {
          if (!result || key !== self.preview.key) { return; }
          var hadSuggestions = self.preview.suggestions.length;
          self.preview.suggestions = result.suggestions || [];
          self.preview.data = result.object;
          self.preview.blocked = result.blocked || [];
          self.renderBlocked();
          self.previewName.textContent = result.object
            ? t('Preview: {object}', {object: result.object.display}) : t('There is no object of this type to preview');
          self.renderLabel();
          if (!hadSuggestions) { self.renderProps(); }
        })
        .catch(function () { /* keep the last preview */ });
    }, force ? 0 : 250);
  };

  Editor.prototype.searchObjects = function (query) {
    var self = this;
    clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(function () {
      var params = new URLSearchParams({object_type: self.preview.type, q: query || ''});
      fetch(self.config.urls.objects + '?' + params.toString(), {credentials: 'same-origin'})
        .then(function (response) { return response.ok ? response.json() : {results: []}; })
        .then(function (result) {
          self.objectResults.innerHTML = '';
          (result.results || []).forEach(function (item) {
            self.objectResults.appendChild(h('button', {type: 'button', class: 'dropdown-item', text: item.display, onclick: function () {
              self.preview.pk = String(item.id);
              self.objectSearch.value = '';
              self.objectResults.classList.remove('show');
              self.mode = 'preview';
              self.fetchPreview(true);
              self.renderToolbarState();
            }}));
          });
          if (!(result.results || []).length) {
            self.objectResults.appendChild(h('span', {class: 'dropdown-item-text text-secondary', text: t('No results found')}));
          }
          self.objectResults.classList.add('show');
        });
    }, 200);
  };

  /* ---- Start ---------------------------------------------------------- */

  // For pages that build an editor themselves.
  window.NetBoxLabelEditor = Editor;

  document.addEventListener('DOMContentLoaded', function () {
    var root = document.getElementById('nbl-editor');
    var config = document.getElementById('nbl-editor-config');
    if (root && config) { window.netboxLabelEditor = new Editor(root, JSON.parse(config.textContent)); }
  });
})();
