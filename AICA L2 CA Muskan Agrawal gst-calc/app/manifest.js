// Tells the phone or computer how to install the app. Served at /manifest.webmanifest
export default function manifest() {
  return {
    name: "Bahi GST Calculator",
    short_name: "Bahi GST",
    description: "Add or remove GST and make bills, even offline.",
    start_url: "/",
    display: "standalone",
    background_color: "#6d1014",
    theme_color: "#9f1d20",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
