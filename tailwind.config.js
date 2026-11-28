/**
 * Build the local stylesheet once for the demo; the served page has no CDN dependency.
 */
module.exports = {
  content: ["./src/build_viewer.py", "./viewer/**/*.html"],
  theme: { extend: {} },
  plugins: [],
};
