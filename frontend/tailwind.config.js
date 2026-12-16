/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        obsidian: "#070b14",
        panel: "#0e1526",
        card: "#121c31",
      },
    },
  },
  plugins: [],
};
