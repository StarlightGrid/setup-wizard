# Setup steps (reference)

> **Do not fill this in by hand, and do not edit it.** The setup wizard walks you through every step below: double-click `bootstrapper/Initialize.command`. This file is **generated from `steps.json`** by `tools/generate_checklist.py`, so it always matches the wizard. To change a step, change `steps.json` and run the generator.

Numbers are stable: **3.2** always means the same step, and **3.2.1** an instruction or question inside it. A step hidden for some setups (for example in local-only mode) leaves a gap rather than renumbering the rest. Names in angle brackets, such as `<agent-username>`, are values you choose in the wizard. Every question has a default, and defaults are suggestions, never requirements.

Sections numbered **M1, M2, …** are for the **maintainer** only: the owner of the brand, building the whole enterprise from scratch (domain, email, npm scope, hosting). They come from `steps.maintainer.json` and appear only when the wizard is started with `Initialize.command --maintainer`. Everyone else never sees them.

---

## 1. Before you start

### 1.1 Welcome to Starlight Grid setup

This sets up your own Starlight Grid workshop on this Mac. A local setup takes about 10 minutes, and connecting GitHub adds more.

**Why this is needed.** So you know what this will and will not do before it changes anything on your Mac.

A workshop is your own virtual enterprise of agents that builds products. This wizard checks your tools, creates your folders, and, if you want your agents to push code to GitHub, walks you through the accounts and keys they use. Each step tells you what you need at that point.

Nothing is installed without you. Your progress is saved, so you can quit and come back. Nothing you enter leaves this computer, except where a step says it checks with GitHub.

### 1.2 Check your tools

A quick look at what is already on this Mac, and whether you are running the official copy of Starlight Grid. Missing items are not a problem yet, and each one links to where to get it.

**Why this is needed.** Your agents build and test .NET and Angular code and run on Claude Code. A missing tool shows up here, with a link, instead of as a confusing error halfway through a build. Whether you run the official copy or a fork decides how updates reach you.

The wizard itself only needs **git** and **Python 3**, which you already have. The others are needed later, and this shows you where you stand. The last line says whether you run the official copy (**stock**, which receives updates) or a **fork** (which you maintain yourself). It changes nothing.

**The wizard does this for you** (button: "Check my tools").

### 1.3 Will your agents push to GitHub?

This decides which accounts you set up. To change it later, use Reset progress in the wizard and answer again.

**Why this is needed.** Your agents need somewhere to put the code they write, and GitHub is where most people keep it. This choice decides which accounts and keys you set up, and how much separation there is between your agents and your own login.

- **1.3.1** **Separate agent account (recommended).** Your agents push code to your GitHub repositories as their own GitHub user. Every agent commit is clearly theirs, their access can be limited or revoked without touching your own login, and you approve what merges.
- **1.3.2** **Your own account.** Your agents push as you. It is simpler, and fine if your repositories are private and you do not mind your name on the commits. The trade-off: the agents' token and keys can do anything you can on the repositories they cover, so there is less separation.
- **1.3.3** **Local only.** No GitHub account, agent user, or npm scope. Your agents commit to repositories on this Mac, and nothing is pushed or published. The wizard skips the GitHub, agent access, and npm sections.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 1.3.4 | How should your agents work with GitHub? | Separate agent account (recommended) | One of: Separate agent account (recommended), Your own GitHub account (agents commit as you), Local only (no GitHub). |

---

## 2. GitHub

### 2.1 Who owns the repositories?

Repositories live under one GitHub owner: an organization (recommended) or your personal account.

*Only when GitHub mode is separate agent account.*

**Why this is needed.** Every repository the agents create needs an owner on GitHub. Naming it now lets the wizard set sensible defaults and fill in repository locations for you. The check on save catches a typo or wrong account type now, instead of when the agents first try to push.

**You will need:** a GitHub account of your own, to own the repositories (or to create an organization).

If you do not have the owner yet, create it first. You can use the links below, then come back.

- [GitHub: create an organization](https://github.com/account/organizations/new)
- [GitHub: create an account](https://github.com/signup)

> Saving looks the name up on GitHub's public pages, with no sign-in, to confirm it exists and is the type you chose. Only the name is sent. If you will create it later, you can continue anyway when the check fails.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 2.1.1 | Owner type | Organization | One of: Organization, Personal account. Who owns the repositories on GitHub. Both work. |
| 2.1.2 | Owner name | none (required) | The GitHub organization or username that owns the repositories. Its lowercase form is used for the other defaults. |

### 2.2 Your GitHub username

Your agents work in your own personal GitHub account, so the repositories live there and the agents commit as you.

*Only when GitHub mode is your own account.*

**Why this is needed.** The owner is you, and the agents commit under your username, so a single answer sets both. The check on save catches a typo or wrong account type now, instead of when the agents first try to push.

**You will need:** a GitHub account of your own. If you do not have one yet, create it first, then come back.

- [GitHub: create an account](https://github.com/signup)

> From your answer in 1.4 the wizard already knows the owner is a **personal account** and that the agents use this same username, so this is the only question.

> Saving looks the name up on GitHub's public pages, with no sign-in, to confirm it exists and is the type you chose. Only the name is sent. If you will create it later, you can continue anyway when the check fails.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 2.2.1 | Your GitHub username | none (required) | Exactly as it appears on GitHub. |

---

## M1. Domain and email

*Maintainer only: shown with `Initialize.command --maintainer`.*

### M1.1 Register your domain

Your enterprise's own domain: its email addresses now, its public sites later.

**Why this is needed.** The accounts that follow (the agent, npm, hosting) each need an email address that belongs to the enterprise rather than to you, and the public sites (Phase 6) live on this domain. Registering it first means every account uses it from the start.

- **M1.1.1** Register the domain at a registrar you trust. The reference setup uses Namecheap.
- **M1.1.2** Turn on 2FA, auto-renew, and the registrar lock, and keep WHOIS privacy on.

- [Namecheap: search for a domain](https://www.namecheap.com/domains/)

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| M1.1.3 | Domain | <slug>.com | Saved to your settings. A domain is public, so it is safe there. |

### M1.2 Email at your domain

**Why this is needed.** Every account tied to an address at your domain belongs to the enterprise, not to your personal email, and can be handed over later. Receiving is enough: nothing here needs to send mail.

- **M1.2.1** At your registrar, turn on email forwarding with a catch-all to your own inbox, so every address at **<domain>** reaches you.
- **M1.2.2** Use role addresses for the accounts that follow: **agent@<domain>** for the agent account, **npm@<domain>** for npm, and **hosting@<domain>** for hosting.
- **M1.2.3** Send a test message to one of them and check it arrives.

> Registrar forwarding works only while the registrar runs your DNS. Before you move DNS to your hosting provider (in the Hosting section), set up forwarding there first, or these addresses stop working (roadmap 6.11).

**You confirm:** Mail to any address at my domain reaches my inbox.

---

## 3. Private folders

### 3.1 Where Starlight Grid keeps its data

Starlight Grid keeps your secrets and your own data in one folder beside your workspace. Keep the default unless you have a reason not to.

**Why this is needed.** Secrets and your own data must live outside the workspace, because agents can write inside it. A fixed, predictable default keeps the sandbox, backups and updates consistent for everyone.

Your workspace folder is **<root>**, and your settings live in **<operator>**. Secrets and your own data go in a separate folder beside it, **<support>**, so agents working in the workspace cannot read them.

> **Recommended: keep the default.** Secrets are part of how Starlight Grid works, and the sandbox rules assume this location. You can change it, but moving it later means moving the files yourself.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 3.1.1 | Data folder | <support> | Leave as is to use the default. A different folder must be outside your workspace. |

### 3.2 Create folders, config, and secrets file

Creates your folders, writes your settings file, and creates an empty secrets file with private permissions.

**Why this is needed.** This creates the folders and the private secrets file that everything later depends on, with permissions that keep other users and the agents out.

- **3.2.1** **<operator>** holds your settings and progress (agents may read it, so it never holds a secret).
- **3.2.2** **<home>** is for your own use of the products (agents cannot read it).
- **3.2.3** **<secrets>** holds the secrets file and the agent's SSH keys (mode 700, agents cannot read it).
- **3.2.4** **<secrets>/starlight.secrets.env** is created from the template with mode 600. Nothing is overwritten if it already exists.

> The secrets folder must be outside every git repository. The wizard refuses to continue if it is not.

**The wizard does this for you** (button: "Create them").

---

## 4. Agent GitHub access

### 4.1 Create the agent account

Do this in a private or incognito browser window, so you are not signed in as yourself. The next step asks you for the username and email you used.

*Only when GitHub mode is separate agent account.*

**Why this is needed.** GitHub needs a real account for the agents to push code as. A private window keeps you from accidentally signing up while signed in as yourself, and creating it first means you only tell the wizard details that already exist.

> **Have ready for this and the next steps:** access to the agent's email inbox, an **authenticator app** for two-factor authentication, and a **password manager** to keep the recovery codes.

- **4.1.1** Open a **private or incognito** window and go to github.com.
- **4.1.2** Sign up with an email you can read, **not** your personal GitHub email. It can be a plus address on your own mailbox, an alias, or a separate mailbox.
- **4.1.3** Choose any username that is free. GitHub tells you if it is taken. Pick something that makes it clear this is an agent account.
- **4.1.4** Verify the email, then **write down the username and the email**. The next step asks for them.

> If the verification email does not arrive, check spam. Forwarded mail is often filtered.

- [GitHub: create an account](https://github.com/signup)

**You confirm:** I created the account and verified its email.

### 4.2 Tell the wizard about the agent account

Enter the username and email you used to create the agent account. The wizard checks that the account exists on GitHub.

*Only when GitHub mode is separate agent account.*

**Why this is needed.** The wizard needs the real username to check the account exists and to verify the key and token later, and the email so you can find the mail GitHub sends. A separate GitHub user also keeps the agents' commits clearly theirs and their access revocable without touching your own login.

> The username must belong to a **separate GitHub user**, never your own login. The email goes straight into your secrets file and is never shown again.

> Saving looks the username up on GitHub's public pages, with no sign-in, to confirm the account exists. Only the username is sent. If you cannot check right now, you can continue anyway.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 4.2.1 | The agent account's username | none (required) | Exactly as it appears on GitHub. |
| 4.2.2 | The email you signed up with | none (required) | Kept in your secrets file only. **Private:** saved to your secrets file only, never shown again. |

The wizard writes private values straight to your secrets file.

### 4.3 Turn on two-factor authentication

*Only when GitHub mode is separate agent account.*

**Why this is needed.** This account holds a token that can write to your repositories. Two-factor authentication means a stolen password alone is not enough to use it.

- **4.3.1** Signed in as **<agent-username>**, open Settings, then Password and authentication.
- **4.3.2** Turn on 2FA with an authenticator app.
- **4.3.3** Save the recovery codes in your password manager. Do not download them to a loose file.

**You confirm:** 2FA is on and the recovery codes are in my password manager.

### 4.4 Profile and private commit email

*Only when GitHub mode is separate agent account.*

**Why this is needed.** A clear name and bio say what the account is, which GitHub expects of a machine account. Keeping its email private stops the address appearing in commit history.

- **4.4.1** Set the name to **Starlight Agent** and the bio to **Automation account for Starlight Grid**. GitHub allows one machine account alongside your own, and the label makes its purpose clear.
- **4.4.2** In Settings, then Emails, turn on **Keep my email addresses private**. Git commits will use GitHub's no-reply address (`<id>+<agent-username>@users.noreply.github.com`), so the real address never appears in commit history.

**You confirm:** The profile is set and my email is private.

### 4.5 Give the agent access to the organization

*Only when owner type is `organization` and GitHub mode is separate agent account.*

**Why this is needed.** The agent account can only push where it has been given access. Membership of your organization is how it gets it.

- **4.5.1** As **yourself**, open the **<owner-name>** organization, then People, then Invite member.
- **4.5.2** Invite **<agent-username>** with the role **Member**.
- **4.5.3** Switch to the agent account and accept the invitation.

**You confirm:** The agent accepted the invitation.

### 4.6 Give the agent access to your repositories

*Only when owner type is `personal` and GitHub mode is separate agent account.* *Can be skipped for now.*

**Why this is needed.** The agent account can only push where it has been given access. On a personal account, that is granted per repository.

- **4.6.1** As **yourself**, open each repository, then Settings, then Collaborators.
- **4.6.2** Add **<agent-username>** with **Write** access.
- **4.6.3** Switch to the agent account and accept each invitation.

> The repositories do not exist yet, so you may come back to this later. Branch protection is then set per repository (roadmap 0.14).

**You confirm:** I understand and will add the agent to each repository.

### 4.7 Organization settings

*Only when owner type is `organization` and GitHub mode is separate agent account.*

**Why this is needed.** These settings decide what the agent may do in your organization, and the organization's branch rules are what protect `main` from it.

As yourself, open **<owner-name>**, then Settings, then Member privileges:

- **4.7.1** Base permissions: **Write** (the organization has only you and the agent).
- **4.7.2** Repository creation: allow **Public** repositories.

> The agent will be an admin of repositories it creates, so the organization's branch rules (roadmap 0.14) are what protect `main`.

**You confirm:** The organization settings are done.

### 4.8 Generate the agent's SSH keys

Two keys: one to sign in, and a separate one to sign commits.

*Only when GitHub mode is separate agent account or your own account.*

**Why this is needed.** SSH keys let the agents prove who they are to GitHub without a password. A separate key for signing commits lets GitHub mark them Verified.

The wizard generates both keys itself, in **<secrets>/agent**, so a private key never passes through this page. Existing keys are kept and never overwritten.

> The keys have no passphrase because the pipeline runs unattended. The agent sandbox (roadmap 0.18) is what keeps agents from reading this folder.

**The wizard does this for you** (button: "Generate the keys").

### 4.9 Add the public keys to the agent account

Signed in to <account-label>: Settings, then SSH and GPG keys, then New SSH key. These are public keys and safe to copy.

*Only when GitHub mode is separate agent account or your own account.*

**Why this is needed.** GitHub only trusts keys you have registered with the account. Until you add them, every push fails.

*Only when GitHub mode is your own account:*

> These keys act as **you**. Anyone who holds them can push to every repository you can. They stay in your private folder, which agents cannot read.

- **4.9.1** Click **New SSH key**. Give the first key the title below, set its key type to **Authentication Key**, and paste the key.
- **4.9.2** Add the second key the same way, with its own title below and the key type **Signing Key**.

Title for the authentication key: `Starlight Grid agent (authentication)`

Authentication key: shown by the wizard (a public key, safe to copy)

Title for the signing key: `Starlight Grid agent (signing)`

Signing key: shown by the wizard (a public key, safe to copy)

**You confirm:** Both keys are added to the agent account.

### 4.10 Test the agent's key

Checks that GitHub accepts the key and that it belongs to the right account, without touching your own SSH setup.

*Only when GitHub mode is separate agent account or your own account.*

**Why this is needed.** This proves the whole key setup works before anything depends on it, and that the key belongs to the account you intended.

The test uses only the key the wizard generated and its own known-hosts file in **<secrets>/agent**. Your own `~/.ssh` is not read or changed. The signed-commit test happens later, in roadmap 0.13.

**The wizard does this for you** (button: "Run the test").

### 4.11 Create the agent's access token

Signed in to <account-label>. The token goes straight into your secrets file and is never shown or logged.

*Only when GitHub mode is separate agent account or your own account.*

**Why this is needed.** The token lets the pipeline use GitHub's API: open pull requests, create repositories, and publish packages. It lives in the secrets file and expires, so a leak is limited in time.

*Only when GitHub mode is your own account:*

> This token lets the agents act as **you** on every repository it covers. Where you can, choose a token limited to the repositories you want them to use.

- **4.11.1** Open Settings, then Developer settings, then Personal access tokens, then **Tokens (classic)**. (Fine-grained tokens cannot publish GitHub Packages.)
- **4.11.2** Click **Generate new token**, then **Generate new token (classic)**, and enter this in the **Note** field. It only labels the token, so you can recognise it later.

Note for the token: `Starlight Grid agent pipeline`

- **4.11.3** Select the scopes **repo**, **workflow**, **read:org**, and **write:packages**.
- **4.11.4** Set the expiry to **90 days**, then add the renewal reminder below to your calendar.

Calendar reminder 80 days from today: Renew the Starlight Grid agent's GitHub token. The wizard offers buttons for Apple Calendar and Google Calendar.

- **4.11.5** Paste the token below. The wizard checks it with GitHub and confirms it belongs to **<agent-username>**.

> Do not save the token as a separate file, and never paste it anywhere else, including in a chat.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 4.11.6 | Agent token | none (required) | **Private:** saved to your secrets file only, never shown again. |

The wizard writes private values straight to your secrets file.

---

## 5. Commit identity

### 5.1 Commit identity for the agent account

Filled in from the agent account, so you can usually just continue.

*Only when GitHub mode is separate agent account.*

**Why this is needed.** Git will not record a commit without a name and email. This sets what the agents put on their commits, and it leaves your own git settings untouched.

The name is the agent's username, and the email is GitHub's **no-reply** address for that account, which the wizard worked out when it checked the account. This is what shows on every agent commit. Your own git settings are never changed.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 5.1.1 | Commit name | <agent-username> | The name shown on the agents' commits. |
| 5.1.2 | Commit email | <noreply-email> | GitHub's no-reply address for the agent account, built from its numeric id. The wizard reads the id from GitHub when it checks the username in 4.2. If it could not, type the address from the agent account's GitHub email settings. |

### 5.2 Commit identity for your account

The agents commit as you. This is the name and email on those commits.

*Only when GitHub mode is your own account.*

**Why this is needed.** Git will not record a commit without a name and email. This sets what the agents put on their commits, and it leaves your own git settings untouched.

The default is your username and GitHub's **no-reply** address, so your real email stays out of the history. You can instead copy the identity from your own git configuration, or type your own. Your own git settings are never changed.

> Whatever you choose appears on every commit the agents make, including in public history if you ever push a repository publicly.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 5.2.1 | Commit name | <owner-name> | The name shown on the agents' commits. Your GitHub username unless you change it. |
| 5.2.2 | Commit email | <noreply-email> | GitHub's no-reply address for your account, built from its numeric id. The wizard reads the id from GitHub when it checks your username. If it could not, type the address from your GitHub email settings (Settings, then Emails). |

### 5.3 Commit identity for local-only work

Even with no GitHub, every commit needs a name and email. The defaults are safe, and you can change them.

*Only when GitHub mode is local only.*

**Why this is needed.** Git will not record a commit without a name and email, even for repositories that never leave this Mac. This sets what the agents put on their commits, and it leaves your own git settings untouched.

The defaults say who made the commit and contain nothing personal. You can instead copy the identity from your own git configuration, or type your own. Your own git settings are never changed.

> These repositories stay on this Mac. If you ever push one to GitHub, the name and email you choose here will be in its history.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| 5.3.1 | Commit name | Starlight Agent | The name shown on the agents' commits. |
| 5.3.2 | Commit email | agent@starlight.invalid | A clearly fake address is fine, and keeps nothing personal in the history. |

---

## M2. npm scope

*Maintainer only: shown with `Initialize.command --maintainer`.*

### M2.1 Claim your npm scope

Reserve your name on npmjs.com, so nobody else can publish packages under it.

**Why this is needed.** Packages are found by name. Owning the scope on npmjs.com stops anyone else publishing packages that look like yours.

- **M2.1.1** Create an npm account with **npm@<domain>**, and turn on 2FA.
- **M2.1.2** Create an npm organization named **<slug>**. That claims the scope **@<slug>**.
- **M2.1.3** Add your personal npm account as a second owner, so you cannot lock yourself out.

- [npm: create an account](https://www.npmjs.com/signup)
- [npm: create an organization](https://www.npmjs.com/org/create)

> Your agents publish to GitHub Packages under **@<slug>**, which needs no npm account. This only reserves the same name on the public registry.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| M2.1.4 | npm account email | none | Added to the privacy scan's denylist, so it can never be committed. **Private:** saved to your secrets file only, never shown again. |

The wizard writes private values straight to your secrets file.

---

## M3. This Mac

*Maintainer only: shown with `Initialize.command --maintainer`.*

### M3.1 Machine settings

Starlight Grid runs unattended, so this Mac must stay on and be encrypted.

*Can be skipped for now.*

**Why this is needed.** Agents run unattended for hours. A machine that sleeps, restarts, or is not encrypted would interrupt their work or expose your keys.

- **M3.1.1** Full-disk encryption is on (FileVault).
- **M3.1.2** The machine stays on, with automatic sleep and automatic restart off. Check System Settings, then Energy (or Battery on a laptop).

The wizard can check part of this for you.

**You confirm:** These settings are right for this Mac.

---

## M4. Hosting (Phase 6)

*Maintainer only: shown with `Initialize.command --maintainer`.*

### M4.1 Hosting account

Needed from Phase 6, when the public sites go live. Skip it until then, and come back with --maintainer.

*Can be skipped for now.*

**Why this is needed.** The qa and prod servers and the public sites run here from Phase 6. An account and a billing alert cost nothing, and the alert stops a mistake from becoming a large bill.

- **M4.1.1** Create a DigitalOcean account (the reference provider) with **hosting@<domain>**, and turn on 2FA.
- **M4.1.2** Create a Project for the enterprise.
- **M4.1.3** Set a billing alert at the most you are willing to spend in a month (roadmap 6.14).

- [DigitalOcean: sign up](https://cloud.digitalocean.com/registrations/new)

> Not here: API tokens, the server's region and size, and storage buckets. The agents ask for those in `HUMAN_ACTION_REQUIRED.md` when Phase 6 needs them (roadmap 6.0), so no live token waits around unused.

| # | Question | Default | Notes |
| :--- | :--- | :--- | :--- |
| M4.1.4 | Hosting account email | none | Added to the privacy scan's denylist, so it can never be committed. **Private:** saved to your secrets file only, never shown again. |

The wizard writes private values straight to your secrets file.

### M4.2 Move DNS to the hosting provider

Do this with the hosting account, in this order, so mail keeps working.

*Can be skipped for now.*

**Why this is needed.** Certificates for the public sites are issued through the DNS provider (Let's Encrypt DNS-01), so DNS must live where the servers can manage it. Setting up mail first keeps every account's address working through the move.

- **M4.2.1** In DigitalOcean, add **<domain>** under Networking, then Domains.
- **M4.2.2** Set up inbound mail forwarding that works with DigitalOcean DNS (a forwarding service's MX records) and add its records there (roadmap 6.11).
- **M4.2.3** At your registrar, change the nameservers to **ns1.digitalocean.com**, **ns2.digitalocean.com**, and **ns3.digitalocean.com**.
- **M4.2.4** Once the change has spread (it can take up to 48 hours), send a test message to **agent@<domain>** and check it still arrives.

**You confirm:** DigitalOcean runs my DNS and mail to my domain still arrives.

---

## 6. Finish

### 6.1 Finish setup

Saves your settings, fetches the next repositories, and starts Starlight Grid Nexus.

**Why this is needed.** This writes your final settings and fetches the rest of Starlight Grid, so your agents have the rules they follow and their definitions to work from.

- **6.1.1** Writes the final settings file.
- **6.1.2** Fetches three repositories into your workspace, when they are published: `governance` (the rules and plan your agents follow), `claude-library` (the definitions of your agents), and `nexus` (the dashboard where you watch and direct your agents).
- **6.1.3** Starts `nexus/Initialize.command`, then this wizard exits.

> Not part of this setup: the long-lived Claude token (`claude setup-token`) and a headless test run are needed only when the pipeline first calls Claude unattended, so they come later (roadmap 0.11). When you create the token, it goes in your secrets file, never in a chat or a repository.

**The wizard does this for you** (button: "Finish").
