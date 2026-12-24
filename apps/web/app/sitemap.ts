import type { MetadataRoute } from 'next';
const API = process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || 'http://api:8000/api/v1';
const SITE = process.env.NEXT_PUBLIC_SITE_URL || 'https://interniqbd.com';
async function getItems(path: string) { try { const r=await fetch(`${API}${path}`,{next:{revalidate:900}}); return r.ok ? await r.json() : []; } catch { return []; } }
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [jobs, companies] = await Promise.all([getItems('/internships?limit=100'),getItems('/companies?limit=100')]);
  const staticRoutes=['','/guides','/internships','/companies'];
  return [
    ...staticRoutes.map(path=>({url:`${SITE}${path}`,lastModified:new Date(),changeFrequency:'daily' as const,priority:path===''?1:0.7})),
    ...jobs.filter((j:any)=>j.verification_status==='verified'&&j.status==='open').map((j:any)=>({url:`${SITE}/internships/${j.id}`,lastModified:j.created_at?new Date(j.created_at):new Date(),changeFrequency:'daily' as const,priority:0.85})),
    ...companies.filter((c:any)=>c.is_active).map((c:any)=>({url:`${SITE}/companies/${c.id}`,lastModified:new Date(),changeFrequency:'weekly' as const,priority:0.65}))
  ];
}
