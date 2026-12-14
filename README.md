[Español](README.es.md) · **English**

![github-profile-galaxy](assets/banner-en.png)

# GitHub Profile Galaxy

A GitHub profile README that redraws itself every day from your public repositories.

![Example profile cards: a galaxy where each bright star is a repository, six project cards and link buttons](assets/example.png)

<sub>Example made with invented data for an imaginary user. See it live: [github.com/valalfuzzi](https://github.com/valalfuzzi)</sub>

## The problem it solves

A profile README goes stale the week after you write it. You publish a new project and your "my projects" section keeps showing last year's work until you remember to edit it by hand.

## What you get

- A galaxy image where each bright star is one of your repositories, sized by its stars.
- Cards for your top 6 projects, with description, topics and a language ring.
- A language card, link buttons and a stats line (repos, stars, contributions, longest streak, followers).

A GitHub Action rebuilds all of it once a day.

## How to set it up

1. Click **Use this template** → **Create a new repository**. Name it exactly like your GitHub username and make it public. (GitHub shows that one repository on your profile page.)
2. Edit `profile.json`: your name, one-line tagline, links, colors and section titles. Write your intro in `README.template.md`.
3. Open the **Actions** tab → **Refresh profile cards** → **Run workflow**. If Actions is off, turn it on first.

**You'll know it worked when** your profile page shows the galaxy. That first run replaces this README with your profile, and after that it refreshes every day at 06:00 UTC.

Want to preview on your computer first? Run `python3 scripts/build.py` (Python 3.9 or newer, plus `GITHUB_TOKEN` set or the `gh` command logged in). It writes `README.md` and `assets/` in place.

## It's safe because…

It only reads public GitHub data, and it only writes to its own repository. The Action has one permission, `contents: write`, which lets it commit `README.md` and the images in `assets/` to this repo. It uses the temporary token GitHub creates for each run, so you don't add any keys. It also only runs in a repo named like your username, so a copy with another name never overwrites its own README.

<details>
<summary>Technical background</summary>

- **Stack:** Python standard library only. One GitHub GraphQL query, SVGs written as text, CSS animations that switch off for people who prefer reduced motion.
- **Username:** `$PROFILE_USERNAME`, then `profile.json`, then the repo owner (in Actions), then `gh api user`.
- **Offline build:** `python3 scripts/build.py --data saved-response.json` builds from a saved API response.
- **Limits:** reads your first 100 public, non-fork repos. The galaxy labels the 8 most recently pushed. GitHub caches README images, so a refresh can take a few minutes to show.
- **Tests:** `python3 -m unittest discover -s tests`, no network, with invented data in `tests/fixtures/`.

</details>

## Questions

- Shared as-is: open an issue and I'll look when I can.
- MIT license.

## More tools like this

I publish free tools like this one in my newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com) (in Spanish).

## Who made it

Me, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), a Notion consultant and AI systems architect at [Nerd Heart](https://nerdheart.net). If you want something like this for your business, or have an idea to make it better, email me at [team@nerdheart.net](mailto:team@nerdheart.net) or visit [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
