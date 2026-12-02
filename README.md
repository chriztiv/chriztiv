<div align="center">
  <img src="profile/cards/01-header.svg" width="100%" alt="Christiv — GitHub profile header" />
  <br/>
  <img src="https://komarev.com/ghpvc/?username=chriztiv&amp;color=FF8A3D&amp;style=flat-square" alt="Profile views" />
  <br/><br/>
  <img src="profile/cards/02-about.svg" width="100%" alt="About Christiv" />
  <br/><br/>
  <img src="profile/cards/03-tech-stack.svg" width="100%" alt="Technology stack" />
  <br/><br/>
  <table width="100%"><tr>
    <td width="49%"><img src="profile/cards/04-github-stats.svg" width="100%" alt="GitHub statistics" /></td>
    <td width="49%"><img src="profile/cards/05-languages.svg" width="100%" alt="Most used languages" /></td>
  </tr></table>
  <br/>
  <img src="profile/cards/06-streak.svg" width="100%" alt="Contribution streak" />
  <br/><br/>
  <img src="profile/cards/07-contribution-tetris.svg" width="100%" alt="Contribution calendar" />
  <br/><br/>
  <img src="profile/cards/08-activity.svg" width="100%" alt="Recent contribution activity" />
  <br/><br/>
  <img src="profile/cards/09-trophies.svg" width="100%" alt="Trophy cabinet" />
  <br/><br/>
  <img src="profile/cards/10-achievements.svg" width="100%" alt="GitHub achievements" />
  <br/><br/>
  <img src="profile/cards/11-coding-platforms.svg" width="100%" alt="Competitive programming profiles" />
  <br/><br/>
  <img src="profile/cards/12-projects.svg" width="100%" alt="Selected projects" />
  <br/><br/>
  <img src="profile/cards/13-links.svg" width="100%" alt="Seven ways to connect" />
</div>

---

## Set up your profile

1. Create a **public repository named `chriztiv`** under the GitHub account `chriztiv` (the special `username/username` profile repository).
2. Copy the contents of this folder into the repository root.
3. Edit [`profile/config.json`](profile/config.json) and replace the `ADD_...` values. In particular, add your college years, email, LinkedIn and coding-platform URLs/counts. Confirm project links and visibility labels before publishing.
4. Push to the repository. The workflow runs on changes under `profile/**`, and the first run replaces the clearly labelled sample cards with your live public GitHub data.

## Local rendering

```bash
python -m pip install fonttools pillow brotli
GITHUB_USERNAME=chriztiv GITHUB_TOKEN=YOUR_GITHUB_TOKEN python profile/render.py
```

`profile/render.py` writes all 13 SVG cards into `profile/cards/` and refreshes `profile/icons.json` with Simple Icons path data. It uses the GitHub GraphQL API for the contribution calendar, commits, pull requests, issues, stars, followers, repositories, contributed-to repositories, account age and language bytes. It also attempts to retrieve your avatar and public achievement labels. The renderer uses standard-library networking, Pillow for avatar sampling and fontTools to subset the Bricolage Grotesque 500/700/800 and Fragment Mono WOFF2 fonts to each card's visible text. SVG text widths are measured from the font's `hmtx` metrics.

For a frozen, animation-free render:

```bash
STATIC=1 GITHUB_USERNAME=chriztiv GITHUB_TOKEN=YOUR_GITHUB_TOKEN python profile/render.py
```

The cards use SVG, CSS keyframes and SMIL only—no JavaScript. CSS and SMIL motion are suppressed for reduced-motion preferences. If the API is unavailable or no token is supplied, the renderer uses clearly labelled sample data. The coding-platform counts and personal links are configuration fields, not guessed values. GitHub's SVG image sandbox can differ from a full browser, so check the profile after the first push as well.

## Automated refresh

`.github/workflows/profile-cards.yml` runs daily, on `workflow_dispatch`, and when files under `profile/**` change. It uses Python 3.12, the repository's `GITHUB_TOKEN`, and `contents: write`; it commits generated files from `profile/cards/` only when those cards have changed.
