/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",   // aplikace má vždy tmavý vzhled (třída "dark" na <html>) kvůli tmavému pozadí
  theme: { extend: {} },
  plugins: [],
};
