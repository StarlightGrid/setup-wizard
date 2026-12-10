# Bootstrapper, Setup Wizard, and Nexus: Design

Status: **wizard v0 is built** (`steps.json`, the server, the page, the allowlisted actions, and tests). The bootstrapper's hand-off to it works. Nexus is not built. This records every decision made so far. Roadmap deliverables: 0.21 (`bootstrapper`), 0.22 (`setup-wizard`), 0.23 (Nexus v0). Rules come from the Charter in `governance` (2.11.6, 2.13, 6.4.3, 9.7.14).

## 1. Audiences and goal

Starlight Grid has two audiences (Charter 2.13.11):

- **Product users** download a released product and run it. They arrive from a product's own download page, never through this repository, so the wizard does not address them at all. They need no GitHub account, no agents, and no setup wizard.
- **Workshop operators** run their own virtual enterprise of agents. This design is for them.

People who want to contribute to Starlight Grid itself are a later, separate audience (forks and pull requests), and are out of scope here.

**The maintainer** is the owner of the brand, building the whole enterprise from scratch: the CEO today, or anyone starting a new enterprise from this one. The maintainer runs the same wizard with `Initialize.command --maintainer`, which adds the steps only a brand owner needs (domain, email at the domain, the npm scope, this Mac's always-on and encryption settings, hosting and DNS). Those steps live in `steps.maintainer.json`, separate from the consumer steps, so the everyday path stays short and the from-scratch path is never lost. Every shared step exists once, so the two paths cannot drift apart. Maintainer sections are numbered M1, M2, and so on, so consumer step numbers never change, and the generated checklist lists both. A step belongs there only if it sets something up that the brand owner alone needs. Credentials that Phase 6 needs (API tokens, server region and size, buckets) are not wizard steps: the agents ask for them in `HUMAN_ACTION_REQUIRED.md` when they are needed (roadmap 6.0).

Three words are easy to mix up, so they are kept apart: the **audience** (product user or workshop operator) is who you are and decides whether you use the wizard at all; the **edition** (stock or fork) is which copy you run, and the wizard detects it and reports it, with no question; the **GitHub mode** (agent account or local only) is the one real choice the wizard asks. An operator chooses one of three GitHub modes early in the wizard: **separate agent account** (recommended, the default), **own account** (agents commit as the operator, which is simpler and suits private repositories, with less separation, and the wizard says so), or **local only** (no GitHub, agent, or npm setup; agents commit to repositories on the Mac with nothing pushed).

## Goal

A new operator clones one repository, double-clicks one file, and is walked through everything needed to run their own Starlight Grid deployment: folders, accounts, keys, and tokens. The result is the Starlight Grid Nexus dashboard. The same flow must work for the CEO and for anyone adopting the project.

## 2. Repositories

All in the GitHub organization `StarlightGrid`, cloned side by side in one parent folder (reference: `StarlightGrid/`). Repository names carry no `starlight-` prefix and use clear, unabbreviated names.

| Repository | Role |
| :--- | :--- |
| `bootstrapper` | The only thing a new operator clones. Small launcher. |
| `setup-wizard` | The wizard, its allowlisted actions, and templates. Cloned and started by the bootstrapper. |
| `nexus` | The Starlight Grid Nexus dashboard. Cloned and started by the wizard when it completes. |
| `claude-library` | Source of truth for agent, skill, command, and hook definitions. Cloned by the wizard alongside `nexus`, so a new workspace has the profile source ready (roadmap 0.1). |
| `governance` | The Charter, roadmap, and policies: the vision and rules the agents work from and refer to. **Required for a workshop**, so the wizard fetches it. Not needed to run the wizard itself. |

Later repositories (not part of this design): `infrastructure`, `core`, `kanban-board`, `agent-studio`, `template`, `hub`, `sqlite`, `logger`, `status`, `analytics`.

Code identifiers keep the brand prefix: `Starlight.*` namespaces, the `@starlight-grid` npm scope, service IDs. There is no rebranding or white-label setting; Starlight Grid is one owned brand.

## 2a. Stock and fork operators (Charter 2.13.13)

- **Stock:** the operator clones from the Starlight Grid organization, changes nothing, follows the published governance and agent definitions, and receives updates.
- **Fork:** an operator who wants to change anything, including the governance, forks the repositories they change (or edits a local clone in local-only mode). They own those repositories and manage their own updates.
- **State decides updates, not the label.** Git reports each repository as clean, modified, or diverged. A clean one updates to the latest verified release (`Stable` by default). A modified or diverged one is never overwritten: it shows both sides, trial-merges in a throwaway copy, runs the tests, and waits for approval. Claude may advise on the risk, never decide (deferred).
- **Settings stay out of the repositories** (`operator/` and the secrets folder), so they never conflict with an update.
- **Upstream is configurable:** `bootstrapper/upstream.conf` and `setup-wizard/upstream.json` hold the organization URL, so a fork points to its own repositories.
- Update tooling is roadmap 3.51, shown in Nexus.
- **In the wizard:** a "Stock or fork?" step reports which edition is running and why (where it was fetched from, and whether it has local changes), and says what that means for updates. The edition and the upstream URL are recorded in `starlight.config.json`, and at finish each fetched repository's starting commit is recorded as a baseline, so the update tooling can later tell clean from modified. A fork's wizard fetches the other repositories from its own upstream file.

## 3. The bootstrapper (`bootstrapper`, roadmap 0.21)

**Launcher** (macOS only, double-click to run): `Initialize.command`, the same entry name every repository has (Charter 2.16). Windows and Linux workstations are out of scope (Charter 2.13.3).

**Behavior.** It opens a terminal and prints every step in plain language before doing it, for example "Checking for git... found", "Checking for Python 3... not found, install it? (y/n)".

1. Check that this is macOS.
2. Confirm it sits in a `StarlightGrid` workspace folder (Charter 2.15). It creates no folders; the wizard creates `home` and `secrets`. It does not check for .NET: the wizard does that.
3. Check for `git` and Python 3. If either is missing, offer to open Apple's installer for the Command Line Tools. **Nothing is installed without the operator's consent.**
4. Fetch `setup-wizard` at the **pinned commit** from `wizard.version`, confirm the release tag points to it, and refuse to start if the copy has modified or untracked files.
5. Run the wizard's own `Initialize.command`, which checks for Python 3.9 or newer, starts the wizard, and opens the browser.
6. Stay open in the terminal, showing what the wizard is doing, until it finishes.

**Rules.**
- A failed step stops with a clear message and what to do next. It never continues past a failure.
- It never asks for, stores, logs, or sends a secret.
- It is deliberately tiny, so it is easy to read and audit.
- Python is chosen because it is close to universal and its standard library can serve the wizard with no dependencies. The bootstrapper sits outside the product stack (.NET and Angular), like the Phase 0 `bootstrap-relay` runner.

## 4. The setup wizard (`setup-wizard`, roadmap 0.22)

**What it is.** A small Python standard-library web server for a browser UI, plain HTML, CSS, and JavaScript, no build step.

**Security model.** The wizard can write files and run key generation, so it is locked down:
- Binds to `127.0.0.1` only, never a network interface.
- A random token per run, required on every request, and an `Origin` check, so a web page in another tab cannot call it.
- A fixed **allowlist of actions** (`wizard/actions.py`), for example create folders, generate SSH keys, run the key test, run the `claude` checks, write config and the secrets file. It never runs a command supplied by the page: the page names a step, and `steps.json` decides which action runs.
- Secret values are never logged or echoed. SSH keys are generated by the wizard itself so private keys never pass through the page. For the GitHub token, the value goes straight into the secrets file (mode `600`) through a hidden field or a terminal prompt.
- It exits when the wizard finishes.

**Content.** The steps are defined in `steps.json` (plus `steps.maintainer.json` for the maintainer path), which is the source of truth. `docs/PHASE0_CEO_CHECKLIST.md` is a plain-text reference of the same steps and is not filled in by hand:
- Locations and the account email conventions.
- A: create and configure the `Starlight-Grid-Agent` account, org membership, org settings, SSH keys, token, and the key test.
- B: folder layout and the secrets file. Machine settings (FileVault, no sleep, no automatic restart, checked automatically) are a maintainer step: the reference deployment runs around the clock, but an operator may choose not to.
- C: Claude. The `claude setup-token` and headless-run checks are **noted but skipped for now** (roadmap 0.11); setup only checks that Claude Code is installed locally (`claude --version`, no API call).
- D: answers for the Gate 1 interview.

**Order.** The wizard never asks about something before the user has reached it. It opens with a welcome (what to have ready, with sign-up links) and a tools check (git, Python, Claude Code, .NET 10, Node.js and npm, with a download link for anything missing). Each question then sits in its own section: the GitHub owner in the GitHub section, the agent username and email in the agent account section, and, for the maintainer, the domain right after the GitHub owner, so its email addresses exist before any account needs one. Operators are never asked for an npm scope: it is `@` plus the GitHub owner's name, because GitHub Packages requires that. External sites are linked wherever the user has to go.

**Behavior.**
- Each step shows the exact command or click path, with the operator's own values filled in, and a "how to check it worked" test.
- Steps are ordered; a step cannot be marked done until its prerequisite passes.
- Where possible the wizard performs and verifies the step itself (folders, keys, the `ssh -T` test). Where it cannot (creating accounts, 2FA), it guides and asks for confirmation.
- **Progress** saves to `progress.json` in `operator/` (see section 5). A reset button restores a clean state, so the walk-through can be repeated. Nothing is ever committed ticked.
- Output: `operator/starlight.config.json` (per operator) and the secrets file.

## 5. Locations and files

Defaults (operator can change them, and they are recorded in `starlight.config.json`):

| Variable | Default | Agents may |
| :--- | :--- | :--- |
| `STARLIGHT_ROOT` | `~/Development/StarlightGrid` (the workspace folder) | write |
| `STARLIGHT_OPERATOR` | `$STARLIGHT_ROOT/operator` | read only |
| `STARLIGHT_BASE` | `~/Development/StarlightGridSupport` (beside the workspace) | n/a (parent) |
| `STARLIGHT_HOME` | `$STARLIGHT_BASE/home` | not read |
| `STARLIGHT_SECRETS` | `$STARLIGHT_BASE/secrets` | not read |

**The layout is a contract (Charter 2.15).** `StarlightGrid/<repository>`, one sibling folder per repository, named exactly as the repository. The bootstrapper clones into it and the wizard finds its siblings through it, so both can assume it. The contract fixes where things are, and does not allow one repository to depend on another's files at build or run time.

```
~/Development/StarlightGrid/       workspace folder (STARLIGHT_ROOT)
├── bootstrapper/
├── setup-wizard/
├── governance/
├── ...one folder per repository
└── operator/                      per-operator state, not a repository (STARLIGHT_OPERATOR):
                                   starlight.config.json, progress.json, nodes.local.json, Nexus page
~/Development/StarlightGridSupport/home/      beside the workspace, agents cannot read
~/Development/StarlightGridSupport/secrets/   beside the workspace, agents cannot read
```

Secrets (Charter 9.7.14):
- One file, `starlight.secrets.env`, mode `600`, in a mode `700` folder **outside every git work tree**. `setup-secrets.sh` refuses a location inside a repository.
- Template `templates/secrets.example.env` lists names only: the agent GitHub token, the two SSH key paths, the Claude token, the private account email addresses, and later the DigitalOcean, Spaces, and SMTP names.
- Replaceable secrets are not backed up (re-create and rotate). Irreplaceable ones (backup key, updater signing key, code-signing certificates) live in two places: the password manager and an offline encrypted copy. Recovery codes stay offline, never loose in `Downloads`. Time Machine backups are encrypted.

Git-ignored in every repo: `*.secrets.env`, `starlight.config.json`, `secrets/`, `home/`, and in the wizard `progress.json` and `nodes.local.json`.

## 6. Starlight Grid Nexus (repo `nexus`, roadmap 0.23)

Its own repository. When the wizard completes successfully it clones `governance`, `claude-library`, and `nexus` into the workspace and runs `nexus/Initialize.command`, exactly as the bootstrapper starts the wizard. Nexus is a local server (so status can be live), not a one-time page. Each service and setup item is a **node** with a status. Nexus reads a shipped `nodes.json` registry plus `operator/nodes.local.json`.

- **v0 nodes:** workshop, agent account, secrets, repositories, toolchain.
- **Later:** every service (`kanban-board`, `agent-studio`, products) registers itself as a node, and Nexus shows live health.

**Open decision:** how Nexus relates to the Studio control room (roadmap 2.17) and `hub` (Charter 9.1.2). Suggested: Nexus is the dashboard as a whole, Studio's control room is a view within it, and `hub` is the service behind it.

## 7. Accounts and email (reference deployment)

A Namecheap catch-all forwards every address at the domain to the CEO's personal inbox, so mail can be received but not sent.

| Account | Address |
| :--- | :--- |
| GitHub agent account `Starlight-Grid-Agent` | `<agent-email>`; commits use the GitHub no-reply address |
| npm (owner of `@starlight-grid`) | `<npm-email>`, plus a personal second owner |
| DigitalOcean and Spaces (Phase 6) | `<hosting-email>` |
| Registrar, password manager, own GitHub | Personal address |

**Privacy:** real addresses are never committed; they live in the secrets file (`AGENT_EMAIL`, `NPM_EMAIL`, `HOSTING_EMAIL`) and the password manager, not in `starlight.config.json`.

**Constraint:** the domain's nameservers must not move to DigitalOcean until inbound forwarding has been recreated there (roadmap 6.11), or these addresses stop working.

## 8. Decisions and constraints this design depends on

- All repos are public, including `governance` (Charter 2.11.1). Nothing machine-specific or secret is committed (2.13, 2.11.3).
- Agents run sandboxed and cannot read secrets or `home` (6.4.3). The wizard runs as the operator, not as an agent.
- A local setup site is documentation and tooling, not a public product site. **Charter 1.1.3 needs a short exemption** (not yet written).
- The walk-through happens in the wizard itself, not by hand on a checklist. The CEO runs it, and the steps in `steps.json` are iterated until they are right.
- The bootstrapper needs a **tagged, verified release** of `setup-wizard` to pin to.

## 9. Open items

- Define Nexus versus Studio and `hub` (section 6).
- Decide pinned release versus latest for the wizard and Nexus clones (section 3). Until the wizard has a release, the bootstrapper offers to run a local copy, with consent each time.
- Write the 1.1.3 exemption for the setup site.
- Choose the verification method for the pinned clone (checksum, signed tag, or both).
- ~~Claim the npm scope~~ Done: the npm organization `starlight-grid` exists, so the scope is `@starlight-grid`. The second owner and 2FA are part of maintainer step M2.1.
- When the token step is enabled (deferred), decide how it is captured without exposing the token (terminal prompt versus hidden field).
- Mail setup: confirm the catch-all delivers, and that GitHub accepts the agent address.
- Walk through the wizard, fold the CEO's notes back into `steps.json`, then publish the repositories and build Nexus (0.23).

## 10. Out of scope here

The wizard does not create the product repositories, run agents, or deploy anything. Those are later roadmap deliverables (Phase 0 onward, 0.1 to 0.20, and Phase 2 for Studio).

## Commit identity, reasons, and inactive steps

- **Commit identity.** Git will not record a commit without a name and email, so every mode has a commit-identity step (section 5, one step per mode). Agent account: the agent's username and GitHub no-reply address, worked out when the token is checked. Own account: the same defaults, with an optional copy of the operator's own git identity. Local only: a safe default ("Starlight Agent", a `.invalid` address), with the same optional copy. The wizard only ever reads the operator's git configuration, after they press the button, shows what it found, and stores nothing until they save. It never writes to any git configuration. The saved identity is `git.authorName` and `git.authorEmail` in the settings file, which roadmap 0.13 turns into the agents' per-process git environment.
- **Why this is needed.** Every step carries a `why` note, shown above its instructions and in the generated checklist. A test fails if one is missing.
- **Inactive steps.** A step that does not apply to the operator's choices is not removed. It stays in the list, struck through, unclickable, with the reason ("Only for: ...") as its tooltip. The server also refuses to act on it. Numbers never change.
