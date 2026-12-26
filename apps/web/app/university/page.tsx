import type { Metadata } from 'next';
import UniversityPortal from './UniversityPortal';

export const metadata: Metadata = {
  title: 'University Career Services | InternIQ BD',
  description: 'Verified university workspace for student affiliation review, career services, campus-only internships and recruitment programs.',
};

export default function UniversityPage() {
  return <UniversityPortal />;
}
