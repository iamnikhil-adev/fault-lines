import type { Metadata } from "next";

import { Directory } from "./directory";

export const metadata: Metadata = {
  title: "Services · Fault Lines",
  description: "Every status page the collector reads, with its open incidents right now.",
};

export default function Services() {
  return <Directory />;
}
