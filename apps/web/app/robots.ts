import type { MetadataRoute } from 'next';
export default function robots(): MetadataRoute.Robots {
  const base = process.env.NEXT_PUBLIC_SITE_URL || 'https://interniqbd.com';
  return { rules: [{ userAgent: '*', allow: '/', disallow: ['/admin', '/dashboard', '/company', '/api/', '/login', '/register'] }], sitemap: `${base}/sitemap.xml`, host: base };
}
