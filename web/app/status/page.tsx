import type { Metadata } from "next";
import { Panel } from "./panel";

export const metadata: Metadata = {
  title: "Status · Fault Lines",
  description: "How fresh this site's data is, and whether its collector is running.",
};

export default function Status() {
  return (
    <main id="main" className="wrap read">
      <h1>This site&apos;s status</h1>
      <div className="prose">
        <Panel />
      </div>
    </main>
  );
}
