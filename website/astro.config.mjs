import { defineConfig } from 'astro/config';
export default defineConfig({ site: 'https://zatrikion.brownbear.gr', devToolbar: { enabled: false },
  redirects: { '/codebase': 'https://github.com/giannistolou/zatrikion' } });
