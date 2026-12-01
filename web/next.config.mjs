/** Static export: Vercel serves plain files, live data comes from the edge API in the browser. */
const config = {
  output: "export",
  images: { unoptimized: true },
  reactStrictMode: true,
};

export default config;
