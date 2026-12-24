/** @type {import('tailwindcss').Config} */

// Eine Farbskala, deren 11 Stufen aus CSS-Variablen kommen (siehe index.css).
// Jede Variable hält RGB-Kanäle („29 33 37"), damit /alpha-Modifier weiter gehen.
const ramp = (name) => Object.fromEntries(
  [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]
    .map(step => [step, `rgb(var(--${name}-${step}) / <alpha-value>)`])
)

// Benannte Rollen des Designs (Design 06 „Anlagenpass“), z. B. bg-frame, text-sub, bg-cta.
const role = (name) => `rgb(var(--${name}) / <alpha-value>)`
const ROLES = Object.fromEntries(
  ['frame', 'tab', 'paper', 'ink', 'sub', 'line', 'rule', 'cta', 'on', 'pale', 'select', 'draw', 'edge']
    .map(n => [n, role(n)]))

// Die Seiten benutzen Tailwind-Paletten; sie werden hier auf die Skalen aus index.css
// umgelenkt. Blau ist Auskunft („im Druck“), Grün gut, Ocker Achtung, Rost „Material
// fehlt“, Rot Fehler, Violett → Stahl (gesehen/nachrangig).
const accent = ramp('akzent')
const red    = ramp('rot')
const green  = ramp('gruen')
const yellow = ramp('gelb')
const rust   = ramp('rost')
const violet = ramp('lila')

export default {
  content: [
    "./index.html",
    "./src/**/*.{js,jsx}",
  ],
  theme: {
    extend: {
      // 641 px: ab hier steht die Leiste fest (darunter Schublade); 961 px: Tablet quer.
      screens: { rail: '641px', quer: '961px' },
      // Keine dauernd pulsierenden Punkte: der Zustand steht als Wort daneben.
      animation: { pulse: 'none' },
      colors: {
        ...ROLES,
        surface: ramp('s'),
        blue: accent, sky: accent, cyan: accent, indigo: accent,
        red, rose: red,
        emerald: green, green, teal: green,
        amber: yellow, yellow, orange: rust,
        violet, purple: violet, fuchsia: violet, pink: violet,
        gray: ramp('s'),
      },
      // Schrift in surface bekommt eine eigene Skala: Die Seiten nutzen
      // text-surface-600/700 als „gedämpft" — im alten Dunkel-Design noch lesbar,
      // auf heller Fläche wären es Linienfarben. Die t-Skala hebt genau diese
      // Stufen auf lesbares Grau; Flächen und Linien bleiben bei --s-*.
      textColor: { surface: ramp('t'), gray: ramp('t') },
      placeholderColor: { surface: ramp('t') },
      // Steuerelemente 4 px, Blätter und Dialoge 6 px.
      borderRadius: {
        sm: '3px', DEFAULT: '4px', md: '4px', lg: '6px', xl: '6px', '2xl': '6px', '3xl': '6px',
      },
      // Schatten nur noch für schwebende Dinge (Menüs, Dialoge, Toasts).
      boxShadow: {
        sm: 'none', DEFAULT: 'none', md: 'none',
        lg: '0 4px 14px rgb(25 30 26 / 0.18)',
        xl: '0 4px 14px rgb(25 30 26 / 0.18)',
        '2xl': '0 8px 28px rgb(25 30 26 / 0.26)',
      },
      // Benannte z-Stufen (seit v1.1.71) statt freier Werte von 10 bis 9999. Reihenfolge:
      // schwebender Hinweis < Leiste < Kopfzeile < Menü < Notaus-Banner < Dialog
      // < Toast (Meldungen bleiben über Dialogen sichtbar) < Update-Sperre über allem.
      zIndex: {
        float: '20', nav: '30', header: '40', menu: '50', alarm: '55',
        dialog: '60', toast: '70', blocker: '100',
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'],
        display: ['"Barlow Condensed"', '"Arial Narrow"', 'system-ui', 'sans-serif'],
        mono: ['"Geist Mono"', 'ui-monospace', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
}
