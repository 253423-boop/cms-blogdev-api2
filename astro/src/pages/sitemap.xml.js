import { loadSiteSnapshot } from "../data/snapshot.mjs";

export async function GET() {
  const site = loadSiteSnapshot();
  const baseUrl = (site.siteUrl || "https://blogdev-ivanna.vercel.app").replace(/\/+$/, "");
  const today = new Date().toISOString().split("T")[0];

  const urls = [
    `  <url>
    <loc>${baseUrl}/</loc>
    <lastmod>${today}</lastmod>
  </url>`,
  ];

  if (site.type === "blogdev") {
    for (const post of site.posts) {
      const lastmod = post.publishedAt
        ? new Date(post.publishedAt).toISOString().split("T")[0]
        : today;
      urls.push(`  <url>
    <loc>${baseUrl}/${post.slug}/</loc>
    <lastmod>${lastmod}</lastmod>
  </url>`);
    }
  }

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.join("\n")}
</urlset>
`;

  return new Response(xml, {
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
    },
  });
}
