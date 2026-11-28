import { readFileSync } from "node:fs";

const slugPattern = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const allowedTags = new Set(["p", "br", "h2", "h3", "h4", "strong", "em", "b", "i", "ul", "ol", "li", "a", "pre", "code", "blockquote"]);
const urlAttributePattern = /\s*(href|title)\s*=\s*("[^"]*"|'[^']*')/gi;

function decodeUrlEntities(value) {
  return value
    .replace(/&#x([0-9a-f]+);?/gi, (_, code) => String.fromCodePoint(Number.parseInt(code, 16)))
    .replace(/&#([0-9]+);?/g, (_, code) => String.fromCodePoint(Number.parseInt(code, 10)))
    .replace(/&(colon|tab|newline);/gi, (_, name) => ({ colon: ":", tab: "\t", newline: "\n" })[name.toLowerCase()]);
}

function validatePublicUrl(value) {
  const normalized = decodeUrlEntities(value).replace(/[\u0000-\u0020\u007f-\u009f]/g, "");
  if (/^https?:\/\//i.test(normalized)) return;
  if (normalized.startsWith("//") || /^[a-z][a-z0-9+.-]*:/i.test(normalized)) {
    throw new Error("El snapshot contiene una URL publica insegura.");
  }
}

function readRequiredString(value, field) {
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`El snapshot no contiene ${field}.`);
  }
  return value.trim();
}

function readPost(value) {
  if (!value || typeof value !== "object") {
    throw new Error("El snapshot contiene una publicacion invalida.");
  }
  const title = readRequiredString(value.titulo, "publicaciones[].titulo");
  const slug = readRequiredString(value.slug, "publicaciones[].slug");
  if (!slugPattern.test(slug)) {
    throw new Error("El snapshot contiene un slug de publicacion invalido.");
  }
  const content = typeof value.contenido === "string" ? validatePublicHtml(value.contenido) : "";
  const category = value.categoria && typeof value.categoria === "object" && typeof value.categoria.nombre === "string"
    ? { name: value.categoria.nombre, slug: typeof value.categoria.slug === "string" ? value.categoria.slug : "" }
    : null;
  const publishedAt = typeof value.fecha_publicacion === "string" && value.fecha_publicacion.trim()
    ? value.fecha_publicacion.trim()
    : (typeof value.actualizada_en === "string" && value.actualizada_en.trim() ? value.actualizada_en.trim() : null);
  const excerpt = typeof value.extracto === "string" && value.extracto.trim()
    ? value.extracto.trim()
    : null;
  const coverImage = typeof value.imagen_portada === "string" && value.imagen_portada.trim()
    ? value.imagen_portada.trim()
    : null;
  return { title, slug, content, category, publishedAt, excerpt, coverImage };
}

function validatePublicHtml(content) {
  if (/\bon[a-z]+\s*=|\bstyle\s*=|javascript\s*:/i.test(content)) {
    throw new Error("El snapshot contiene HTML publico inseguro.");
  }
  for (const match of content.matchAll(/<\/?([a-zA-Z0-9]+)([^>]*)>/g)) {
    const [, tag, attributes] = match;
    if (!allowedTags.has(tag.toLowerCase())) {
      throw new Error("El snapshot contiene una etiqueta HTML no permitida.");
    }
    if (tag.toLowerCase() !== "a" && attributes.trim() && !attributes.trim().startsWith("/")) {
      throw new Error("El snapshot contiene atributos HTML no permitidos.");
    }
    if (tag.toLowerCase() === "a" && attributes.trim()) {
      for (const attribute of attributes.matchAll(urlAttributePattern)) {
        if (attribute[1].toLowerCase() === "href") {
          validatePublicUrl(attribute[2].slice(1, -1));
        }
      }
      const remaining = attributes.replace(urlAttributePattern, "").trim();
      if (remaining && remaining !== "/") {
        throw new Error("El snapshot contiene atributos de enlace no permitidos.");
      }
    }
  }
  return content;
}

export function loadSiteSnapshot() {
  const path = process.env.API2_SNAPSHOT_PATH;
  const type = process.env.API2_SITE_TYPE;
  if (!path || !["blogdev", "landing"].includes(type)) {
    throw new Error("La compilacion no recibio un snapshot o tipo de sitio valido.");
  }
  const snapshot = JSON.parse(readFileSync(path, "utf8"));
  if (!snapshot || typeof snapshot !== "object" || !snapshot.sitio || typeof snapshot.sitio !== "object") {
    throw new Error("El snapshot publico no contiene sitio.");
  }
  const name = readRequiredString(snapshot.sitio.nombre, "sitio.nombre");
  const siteSlug = typeof snapshot.sitio.slug === "string" ? snapshot.sitio.slug : "";
  const siteUrl = typeof snapshot.sitio.url_publica === "string" && snapshot.sitio.url_publica.trim()
    ? snapshot.sitio.url_publica.trim()
    : (process.env.API2_PUBLIC_URL || "https://blogdev-ivanna.vercel.app");
  const posts = Array.isArray(snapshot.publicaciones) ? snapshot.publicaciones.map(readPost) : [];
  const slugs = new Set();
  for (const post of posts) {
    if (slugs.has(post.slug)) throw new Error("El snapshot contiene slugs de publicacion duplicados.");
    slugs.add(post.slug);
  }
  posts.sort((a, b) => {
    if (a.publishedAt && b.publishedAt) {
      return new Date(b.publishedAt).getTime() - new Date(a.publishedAt).getTime();
    }
    return 0;
  });
  const theme = snapshot.plantilla?.estructura?.tema ?? {};
  return {
    type,
    name,
    slug: siteSlug,
    siteUrl,
    posts,
    theme: {
      primaryColor: typeof theme.color_principal === "string" ? theme.color_principal : "#a86f7a",
      contentWidth: Number.isInteger(theme.ancho_contenido_px) ? theme.ancho_contenido_px : 760,
    },
  };
}
