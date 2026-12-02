import type { Metadata } from "next";

import { bySlug, services } from "../../services-data";
import { ServiceView } from "./view";

export const dynamicParams = false;

export function generateStaticParams(): { slug: string }[] {
  return services.map((s) => ({ slug: s.slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const s = bySlug[slug];
  return {
    title: `${s?.name ?? slug} · Fault Lines`,
    description: `Open incidents and status page for ${s?.name ?? slug}.`,
  };
}

export default async function Service({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ServiceView slug={slug} />;
}
