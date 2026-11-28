import { loadSiteSnapshot } from "../data/snapshot.mjs";

export async function GET() {
  const site = loadSiteSnapshot();
  const baseUrl = (site.siteUrl || "https://blogdev-ivanna.vercel.app").replace(/\/+$/, "");

  const robots = `User-agent: *
Allow: /

Sitemap: ${baseUrl}/sitemap.xml
`;

  return new Response(robots, {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
    },
  });
}
