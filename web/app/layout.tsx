import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";
import "./sky.css";
import { SkyControls } from "./sky";

const display = Bricolage_Grotesque({
  subsets: ["latin"],
  variable: "--font-display",
  display: "swap",
});
const serif = Source_Serif_4({ subsets: ["latin"], variable: "--font-serif", display: "swap" });

export const metadata: Metadata = {
  title: "Fault Lines",
  description: "Which internet services go down together, from public status pages.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#fff8ec",
};

// Sets the theme before first paint: the saved choice, else the system's, else light.
const THEME_SCRIPT = `try{var t=localStorage.getItem("faultlines-theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme="light"}`;

const REPO = "https://github.com/iamnikhil-adev/fault-lines";

/** Two rock blocks, the right one slipped down: the fault the site is named for. */
function Mark() {
  return (
    <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true" className="mark-glyph">
      <rect x="3" y="3" width="9" height="13" rx="1.5" />
      <rect x="14" y="10" width="9" height="13" rx="1.5" />
    </svg>
  );
}

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${display.variable} ${serif.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <a className="skip" href="#main">
          Skip to content
        </a>
        <header className="bar">
          <div className="wrap bar-in">
            <Link href="/" prefetch={false} className="mark" aria-label="Fault Lines, live view">
              <Mark />
              <span>Fault Lines</span>
            </Link>
            <nav aria-label="Main" className="nav">
              <Link href="/map" prefetch={false}>
                Map
              </Link>
              <Link href="/services" prefetch={false}>
                Services
              </Link>
              <Link href="/methods" prefetch={false}>
                Methods
              </Link>
              <Link href="/results" prefetch={false}>
                Results
              </Link>
              <Link href="/assistant" prefetch={false}>
                Assistant
              </Link>
            </nav>
            <SkyControls />
          </div>
        </header>
        {children}
        <footer className="foot">
          <div className="wrap foot-in">
            <p>
              Built from the public status pages of about 250 services. Titles and short excerpts
              only; raw pages are never republished.
            </p>
            <p>
              <Link href="/status" prefetch={false}>
                Status
              </Link>{" "}
              · <a href={REPO}>Source and plan on GitHub</a>
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
