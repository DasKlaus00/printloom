/* Nur für Tests: das bisschen DOM, das react-dom zum Aufbauen der echten Oberfläche braucht
   (ohne jsdom, keine neue Abhängigkeit). Kein Layout, keine Ereignis-Weitergabe: Geklickt wird,
   indem der Test die Handler aufruft, die React am Element hinterlegt hat.
   Als ERSTES importieren, react-dom prüft beim Laden, ob es ein `window` gibt. */

import { setMaxListeners } from 'node:events'

const bus = () => {
  const target = new EventTarget()
  setMaxListeners(0, target)          // die ganze App hängt an einem window: keine Leck-Warnung
  return {
    addEventListener: target.addEventListener.bind(target),
    removeEventListener: target.removeEventListener.bind(target),
    dispatchEvent: target.dispatchEvent.bind(target),
  }
}

const RECT = { left: 0, top: 0, right: 1200, bottom: 40, width: 1200, height: 40, x: 0, y: 0 }

class Node {
  constructor(nodeType, nodeName, doc) {
    this.nodeType = nodeType
    this.nodeName = nodeName
    this.ownerDocument = doc
    this.parentNode = null
    this.childNodes = []
    Object.assign(this, bus())
  }
  get firstChild() { return this.childNodes[0] ?? null }
  get lastChild() { return this.childNodes.at(-1) ?? null }
  get nextSibling() {
    const list = this.parentNode?.childNodes ?? []
    return list[list.indexOf(this) + 1] ?? null
  }
  get parentElement() { return this.parentNode?.nodeType === 1 ? this.parentNode : null }
  appendChild(child) { return this.insertBefore(child, null) }
  insertBefore(child, before) {
    child.parentNode?.removeChild(child)
    const at = before ? this.childNodes.indexOf(before) : this.childNodes.length
    this.childNodes.splice(at, 0, child)
    child.parentNode = this
    return child
  }
  removeChild(child) {
    this.childNodes.splice(this.childNodes.indexOf(child), 1)
    child.parentNode = null
    return child
  }
  remove() { this.parentNode?.removeChild(this) }
  contains(other) {
    for (let n = other; n; n = n.parentNode) if (n === this) return true
    return false
  }
  get textContent() { return this.childNodes.map(c => c.textContent).join('') }
  set textContent(value) {
    this.childNodes.forEach(c => { c.parentNode = null })
    this.childNodes = []
    if (value != null && value !== '') this.appendChild(new Text(String(value), this.ownerDocument))
  }
}

class Text extends Node {
  constructor(value, doc) { super(3, '#text', doc); this.nodeValue = value }
  get textContent() { return this.nodeValue }
  set textContent(value) { this.nodeValue = String(value) }
}

export class Element extends Node {
  constructor(tag, doc, ns = 'http://www.w3.org/1999/xhtml') {
    super(1, tag.toUpperCase(), doc)
    this.tagName = this.nodeName
    this.namespaceURI = ns
    this.attributes = {}
    this.style = { setProperty(k, v) { this[k] = v }, removeProperty(k) { delete this[k] } }
    this.scrollTop = 0
    this.scrollLeft = 0
  }
  setAttribute(k, v) { this.attributes[k] = String(v) }
  setAttributeNS(_ns, k, v) { this.setAttribute(k, v) }
  getAttribute(k) { return this.attributes[k] ?? null }
  hasAttribute(k) { return k in this.attributes }
  removeAttribute(k) { delete this.attributes[k] }
  removeAttributeNS(_ns, k) { this.removeAttribute(k) }
  get id() { return this.attributes.id ?? '' }
  get className() { return this.attributes.class ?? '' }
  get classList() { const list = this.className.split(/\s+/); return { contains: c => list.includes(c) } }
  get children() { return this.childNodes.filter(c => c.nodeType === 1) }
  get options() { return this.children.filter(c => c.tagName === 'OPTION') }
  set innerHTML(v) { this.textContent = v }
  matches(selector) { return selector === ':disabled' && this.hasAttribute('disabled') }
  closest() { return null }
  querySelector() { return null }
  querySelectorAll() { return [] }
  getBoundingClientRect() { return RECT }
  get offsetLeft() { return 0 }
  get offsetWidth() { return RECT.width }
  get offsetParent() { return this.parentNode }
  get clientWidth() { return RECT.width }
  get scrollWidth() { return RECT.width }
  focus() {}
  blur() {}
  click() {}
  scrollIntoView() {}
  setPointerCapture() {}
  releasePointerCapture() {}
}

function createDocument() {
  const doc = new Node(9, '#document', null)
  doc.createElement = (tag) => new Element(tag, doc)
  doc.createElementNS = (ns, tag) => new Element(tag, doc, ns)
  doc.createTextNode = (value) => new Text(String(value), doc)
  doc.createComment = (value) => Object.assign(new Node(8, '#comment', doc), { nodeValue: value })
  doc.documentElement = doc.createElement('html')
  doc.head = doc.createElement('head')
  doc.body = doc.createElement('body')
  doc.appendChild(doc.documentElement)
  doc.documentElement.appendChild(doc.head)
  doc.documentElement.appendChild(doc.body)
  doc.activeElement = doc.body
  doc.visibilityState = 'visible'
  doc.getElementById = (id) => find(doc.body, el => el.id === id)
  doc.querySelector = () => null
  doc.querySelectorAll = () => []
  return doc
}

function find(el, test) {
  if (test(el)) return el
  for (const child of el.children) { const hit = find(child, test); if (hit) return hit }
  return null
}

const storage = () => {
  const map = new Map()
  return {
    getItem: k => map.get(k) ?? null, setItem: (k, v) => map.set(k, String(v)),
    removeItem: k => map.delete(k), clear: () => map.clear(),
  }
}

const set = (name, value) => Object.defineProperty(globalThis, name, { configurable: true, writable: true, value })

const location = { pathname: '/', search: '', hash: '', protocol: 'http:', host: 'test', origin: 'http://test', reload() {} }
const go = (_state, _title, path) => { if (path) location.pathname = String(path) }

set('window', globalThis)
Object.entries(bus()).forEach(([k, v]) => set(k, v))
set('document', createDocument())
set('location', location)
set('history', { pushState: go, replaceState: go, back() {} })
set('localStorage', storage())
set('sessionStorage', storage())
set('navigator', { language: 'de-DE', languages: ['de-DE'], userAgent: 'test', clipboard: {} })
set('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }))
set('innerWidth', 1280)
set('innerHeight', 900)
set('scrollTo', () => {})
set('requestAnimationFrame', fn => setTimeout(() => fn(Date.now()), 0))
set('cancelAnimationFrame', clearTimeout)
set('Element', Element)
set('HTMLElement', Element)
set('HTMLIFrameElement', class {})
// Ohne WebSocket fragt der Status-Kanal per HTTP: derselbe Weg wie bei abgerissener Verbindung.
set('WebSocket', class { constructor() { throw new Error('kein WebSocket im Test') } })
set('fetch', async () => ({ ok: true, json: async () => ({}), text: async () => '' }))
set('IS_REACT_ACT_ENVIRONMENT', true)
