import type { Metadata } from 'next';
import './globals.css';
const site = process.env.NEXT_PUBLIC_SITE_URL || 'https://interniqbd.com';
export const metadata: Metadata = {
  metadataBase: new URL(site),
  title: { default: 'InternIQ BD | Find Verified Internships in Bangladesh', template: '%s | InternIQ BD' },
  description: 'Discover internships in Bangladesh, explore verified companies, track applications and prepare for interviews with InternIQ BD.',
  applicationName: 'InternIQ BD',
  keywords: ['internships in Bangladesh','internship opportunities Bangladesh','Dhaka internships','software engineering internship Bangladesh','business internship Bangladesh','fresh graduate jobs Bangladesh','internship preparation','CV review Bangladesh'],
  alternates: { canonical: '/' },
  openGraph: { type: 'website', locale: 'en_BD', siteName: 'InternIQ BD', title: 'InternIQ BD | Find Verified Internships in Bangladesh', description: 'Discover internships, explore companies and prepare for your next opportunity.', url: '/' },
  twitter: { card: 'summary_large_image', title: 'InternIQ BD | Find Verified Internships in Bangladesh', description: 'Discover internships and prepare for your next opportunity.' },
  robots: { index: true, follow: true, googleBot: { index: true, follow: true, 'max-image-preview': 'large', 'max-snippet': -1, 'max-video-preview': -1 } }
};
const organization = { '@context': 'https://schema.org', '@type': 'Organization', name: 'InternIQ BD', url: site, description: 'Internship discovery and preparation platform for Bangladesh.' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en-BD"><body><script type="application/ld+json" dangerouslySetInnerHTML={{__html:JSON.stringify(organization).replace(/</g, '\\u003c')}} />{children}</body></html>; }
