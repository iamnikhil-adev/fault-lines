import type { Metadata } from "next";
import { Board } from "./board";

export const metadata: Metadata = {
  title: "Live map · Fault Lines",
  description: "Every tracked service by category, marked by its worst open incident right now.",
};

export default function MapPage() {
  return <Board />;
}
