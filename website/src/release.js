// The files of the latest GitHub release, read when the site is built.
const page = 'https://github.com/giannistolou/zatrikion/releases';

export async function latestRelease() {
  let release = null;
  try {
    const answer = await fetch('https://api.github.com/repos/giannistolou/zatrikion/releases/latest',
      { headers: { Accept: 'application/vnd.github+json',
        // In GitHub Actions, to stay clear of the anonymous rate limit.
        ...(process.env.GITHUB_TOKEN && { Authorization: `Bearer ${process.env.GITHUB_TOKEN}` }) } });
    if (answer.ok) release = await answer.json();
    else if (answer.status !== 404) console.warn(`GitHub answered ${answer.status}`);
  } catch (error) {
    console.warn(`Could not reach GitHub: ${error.message}`);
  }
  const files = (pattern) => (release?.assets ?? []).filter((a) => pattern.test(a.name))
    .map((a) => ({ name: a.name, url: a.browser_download_url }));
  return { page, version: release?.tag_name ?? null,
    packages: [files(/\.AppImage$/), files(/\.deb$/), files(/\.rpm$/)] };
}
