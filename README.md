# NZ PS5 Pro Stock Watch — GitHub edition

A lightweight GitHub Actions checker for seven New Zealand retailers, targeting a five-minute schedule, with a GitHub Pages dashboard and email alerts.

## What is included

- GitHub Actions workflow scheduled every five minutes (GitHub may delay scheduled runs).
- Checks the seven retailer URLs in `checker/retailers.json`.
- Publishes a static dashboard through GitHub Pages.
- Stores the latest result in a GitHub Gist so the dashboard can refresh without committing a new repository revision every five minutes.
- Sends email only when a retailer changes from a non-available state to an availability signal.
- Clearly separates structured `InStock` evidence from weaker purchase-language signals.
- Does not log in, add products to carts, solve CAPTCHAs, or bypass retailer access controls.

## Important limitations

This is a first-pass page checker, not a guaranteed inventory feed. Retailers use dynamic pages, store selectors, bot protection and different stock systems. Some configured URLs are category pages rather than exact product pages. A result of **Unknown** means the page did not expose a reliable product-specific signal; it does not mean out of stock.

The checker respects each retailer's `robots.txt`. It will skip a URL if robots.txt disallows it or cannot be checked. HTTP 403/429 responses are treated as blocked and trigger a backoff. Do not increase the schedule or attempt to evade retailer restrictions.

A five-minute GitHub Actions schedule is a target, not an exact timer. GitHub can delay scheduled workflows, particularly during busy periods.

## Setup

### 1. Create a GitHub repository

1. Create a new repository on GitHub, e.g. `nz-ps5-pro-stock-watch`.
2. Upload all files from this project, keeping the folder structure.
3. For a private repository, check the GitHub Pages plan/settings available to your account. The Pages site itself may need to be public depending on your plan.

### 2. Enable GitHub Pages

1. Open **Settings → Pages**.
2. Under **Build and deployment**, choose **GitHub Actions**.
3. The included workflow deploys the `site/` directory.

### 3. Create a public GitHub Gist for the live status

The dashboard needs a small public JSON endpoint. This gist contains only retailer status, timestamps, URLs and prices — never email credentials.

1. Create a **public** gist at https://gist.github.com/.
2. Name the file exactly `state.json`.
3. Paste this starter content:

```json
{
  "updated_at": null,
  "retailers": []
}
```

4. Create the gist and copy its Gist ID from the URL. For example, in `https://gist.github.com/your-user/0123456789abcdef`, the ID is `0123456789abcdef`.

### 4. Add GitHub Actions secrets

Open **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret | Value |
|---|---|
| `GIST_TOKEN` | A fine-grained or classic token allowed to update your gist |
| `GIST_ID` | The ID of the public gist created above |
| `SMTP_HOST` | Your email provider's SMTP server |
| `SMTP_PORT` | Usually `587` for STARTTLS |
| `SMTP_USERNAME` | SMTP username |
| `SMTP_PASSWORD` | SMTP password or app password |
| `SMTP_FROM` | Sender address |
| `ALERT_EMAIL` | Address that should receive alerts |

For a classic GitHub personal access token, select the `gist` scope. Keep the token secret. Never put it in the `site/` files.

For Gmail, use an App Password if your account supports it; do not use your normal Google password. Other providers may require different SMTP settings.

### 5. Enable workflow permissions

Open **Settings → Actions → General → Workflow permissions** and select **Read and write permissions** only if needed by the deployment workflow. The stock checker uses the separate Gist token for Gist updates. The Pages deployment workflow requests the standard Pages permissions in its YAML.

### 6. Run the first check

1. Open **Actions**.
2. Select **PS5 Pro stock check**.
3. Choose **Run workflow**.
4. After it completes, open your Pages URL from **Settings → Pages**.
5. The dashboard will read the public Gist and refresh every minute.

The scheduled workflow then runs approximately every five minutes. GitHub Actions can delay runs, so check the timestamp shown on the dashboard.

## Retailer URLs

Edit `checker/retailers.json` to replace category pages with exact PS5 Pro product pages when you have verified them. A product-specific page generally gives a more reliable result than a category page.

Current initial URLs:

- The Warehouse: https://www.thewarehouse.co.nz/p/ps5-pro-console/R2956306.html
- Noel Leeming: https://www.noelleeming.co.nz/c/gaming/playstation-5/ps5-consoles
- Harvey Norman: https://www.harveynorman.co.nz/gaming/consoles/c-playstation/
- JB Hi-Fi: https://www.jbhifi.co.nz/collections/games-consoles/ps5-consoles
- Mighty Ape: https://www.mightyape.co.nz/mn/buy/mighty-ape-ps5-pro-console-39152958-bndl-c/
- PB Tech: https://www.pbtech.co.nz/category/gaming/playstation/consoles
- Sony Store NZ: https://direct.playstation.com/en-nz/

These are starting URLs, not a claim that all seven pages currently expose reliable PS5 Pro inventory data.

## Status definitions

- **Confirmed available** — product-specific JSON-LD offer data names the PS5 Pro and says `InStock`.
- **Availability signal** — PS5 Pro context contains purchase wording, but the page does not provide sufficiently strong structured stock evidence. Verify manually.
- **Out of stock** — product-specific structured data says `OutOfStock`, or the matching product context explicitly says out of stock.
- **Unknown** — no reliable product-specific signal.
- **Blocked** — robots.txt disallows access or the retailer returns an access/rate-limit response.

Email alerts are sent for both confirmed and unverified availability signals. The email labels the evidence level and links to the retailer page. It does not reserve stock.

## Troubleshooting

- **Dashboard says “Waiting for first check”**: manually run the workflow and check its logs.
- **Gist update fails**: verify `GIST_ID` and that `GIST_TOKEN` has permission to update gists.
- **No email**: check SMTP secrets and the workflow logs. Some providers require an app password.
- **Unknown / Blocked**: inspect the page manually. Do not treat these as out-of-stock results.
- **Pages deployment fails**: confirm Pages is set to **GitHub Actions** and inspect the `Deploy dashboard` workflow.

## Privacy and security

The public Gist and Pages dashboard expose retailer status, retailer URLs, price text and check timestamps. Do not add personal information to `retailers.json` or the Gist. SMTP credentials and the Gist token belong only in GitHub Actions Secrets.
