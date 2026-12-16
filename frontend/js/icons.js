/**
 * Hand-authored inline SVG icon helpers (20x20 grid, stroke 1.5, currentColor, no innerHTML).
 */

const SVG_NS = "http://www.w3.org/2000/svg";

const PATHS = {
  subjects: [
    ["rect", { x: "3", y: "4", width: "14", height: "12", rx: "2" }],
    ["path", { d: "M7 8h6M7 12h4" }],
  ],
  calendar: [
    ["rect", { x: "3", y: "4", width: "14", height: "13", rx: "2" }],
    ["path", { d: "M3 8h14M7 2.5v3M13 2.5v3" }],
  ],
  menu: [["path", { d: "M3 6h14M3 10h14M3 14h14" }]],
  "panel-left": [
    ["rect", { x: "3", y: "3", width: "14", height: "14", rx: "2" }],
    ["path", { d: "M8 3v14" }],
  ],
  plus: [["path", { d: "M10 4v12M4 10h12" }]],
  upload: [
    ["path", { d: "M10 13V4M6.5 7.5 10 4l3.5 3.5M4 15.5h12" }],
  ],
  download: [
    ["path", { d: "M10 4v9M6.5 9.5 10 13l3.5-3.5M4 15.5h12" }],
  ],
  trash: [
    ["path", { d: "M4 6h12M8 6V4h4v2M6 6l1 10h6l1-10" }],
  ],
  edit: [
    ["path", { d: "M13.5 3.5 16.5 6.5 7 16H4v-3l9.5-9.5Z" }],
  ],
  refresh: [
    ["path", { d: "M15.5 8A5.5 5.5 0 1 0 14 14M15.5 4v4h-4" }],
  ],
  send: [
    ["path", { d: "M17 3 9 11M17 3l-5 14-3-6-6-3 14-5Z" }],
  ],
  message: [
    ["path", { d: "M4 5h12v8H8l-4 3V5Z" }],
  ],
  preferences: [
    ["circle", { cx: "10", cy: "10", r: "2.5" }],
    ["path", { d: "M10 3.5v2M10 14.5v2M3.5 10h2M14.5 10h2M5.4 5.4l1.4 1.4M13.2 13.2l1.4 1.4M14.6 5.4l-1.4 1.4M6.8 13.2l-1.4 1.4" }],
  ],
  sun: [
    ["circle", { cx: "10", cy: "10", r: "3" }],
    ["path", { d: "M10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M15.3 4.7l-1.4 1.4M6.1 13.9l-1.4 1.4" }],
  ],
  moon: [["path", { d: "M14.5 12.2A5.5 5.5 0 0 1 7.8 5.5a5.5 5.5 0 1 0 6.7 6.7Z" }]],
  monitor: [
    ["rect", { x: "3", y: "4", width: "14", height: "9", rx: "1.5" }],
    ["path", { d: "M7 16h6M10 13v3" }],
  ],
  "chevron-right": [["path", { d: "M8 5l5 5-5 5" }]],
  "chevron-down": [["path", { d: "M5 8l5 5 5-5" }]],
  x: [["path", { d: "M5 5l10 10M15 5l-10 10" }]],
  alert: [
    ["circle", { cx: "10", cy: "10", r: "7" }],
    ["path", { d: "M10 6.5v4.5M10 13.5h.01" }],
  ],
};

export function icon(name, size = 16) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.5");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icon");

  const specs = PATHS[name] || [];
  for (const [tag, attrs] of specs) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      node.setAttribute(k, v);
    }
    svg.appendChild(node);
  }
  return svg;
}

export function productMark(size = 20) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.5");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");

  const rect = document.createElementNS(SVG_NS, "rect");
  rect.setAttribute("x", "3");
  rect.setAttribute("y", "3");
  rect.setAttribute("width", "14");
  rect.setAttribute("height", "14");
  rect.setAttribute("rx", "3");
  svg.appendChild(rect);

  const spine = document.createElementNS(SVG_NS, "path");
  spine.setAttribute("d", "M7 6.5v7M10 6.5h3.5M10 10h2.5M10 13.5h3.5");
  svg.appendChild(spine);
  return svg;
}
