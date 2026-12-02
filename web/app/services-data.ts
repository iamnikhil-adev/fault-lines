// The tracked services. A copy of worker/src/services.json (tests/test_services_sync.py fails if they differ).
import list from "./services.json";

export type ServiceInfo = {
  slug: string;
  url: string;
  name: string;
  role: "upstream" | "downstream";
  category: string;
};

export const services = list as ServiceInfo[];
export const bySlug: Record<string, ServiceInfo> = Object.fromEntries(
  services.map((s) => [s.slug, s]),
);
