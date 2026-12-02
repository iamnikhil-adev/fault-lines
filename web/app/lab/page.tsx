import type { Metadata } from "next";
import { Lab } from "./lab";

export const metadata: Metadata = {
  title: "Scroll lab · Fault Lines",
  description: "Test page for the scroll and 3D patterns, on placeholder data.",
  robots: { index: false, follow: false },
};

export default function LabPage() {
  return <Lab />;
}
