# Changelog

All notable changes to MailTag will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.1.1] - 2026-12-25

### Changed

- Dependencies refreshed to their latest compatible versions.

## [3.1.0] - 2026-12-24

### Added

- `POST /api/v1/run?wait=true` answers when the run is over, with its outcome: n8n needs no fixed delay.
- `/run` and `/run/status` report how many mails were sorted, sent to `5-A revoir` and archived.

### Fixed

- `/run/status` no longer says `ok` when a run failed without an error in the log, such as an unreadable
  folder.

## [3.0.0] - 2026-12-24

Before you upgrade:

- `serve` on any address other than this machine, and `docker compose`, need `WEBHOOK_API_KEY`.
- `[classifier] mode = "laya"` is refused: use `mlx` or `logreg`.
- Without `[imap] auth_server`, mail is no longer taken out of the IMAP junk folder.
- Install local models with `uv sync --extra mlx` or `--all-extras`; the `gmail` extra is gone.
- A scheduler that calls `run` now gets exit code 1 when an account failed.

### Security

- A sender name can no longer fake an address: the address is read before the name is decoded.
- Junk mail is rescued by a rule only if our own mail server reports `dmarc=pass`. Set `[imap] auth_server`
  to keep this for IMAP; Gmail works out of the box.
- `serve` refuses to listen beyond this machine without `WEBHOOK_API_KEY`; so does `docker compose`.
- `secrets/token.json` is written readable by its owner only.
- `/classify-and-move` accepts one mail id, no longer an IMAP range such as `1:*`.

### Changed

- Dependencies refreshed. `transformers` 5.25 or later (GHSA-p9cj-vqc4-6qf6): nomic runs on its built-in
  support, so no code from the model repository is run any more and `einops` is gone. Same embeddings.
- Six packages (Pydantic, PyYAML, python-dotenv and the Google clients) are no longer held at old versions;
  `uv.lock` still fixes what is installed.
- `run` exits with code 1 when an account failed, also when only a move or a folder failed.
- A damaged rule or pending-archive file stops the run instead of being read as empty and overwritten.
- With `[mlx] enabled = false`, mail no rule covers goes to `5-A revoir` without downloading its body.
- The model libraries moved to the `mlx` extra (`uv sync --all-extras` includes it).
- The Docker image installs the versions of `uv.lock`, and compose mounts `secrets/`.

### Fixed

- IMAP connections time out after 60 s instead of hanging, and failed moves are left to the next run
  instead of being repeated on a dead connection.
- An error during a run is no longer reported as a failed connection.
- A mail filed out of `5-A revoir` is still learned from when its category folder was unreadable once.
- Gmail login no longer waits for a browser from the API or a scheduled run.
- Plural bill words and eBill go to `2-A payer`; `no_reply@`, `donotreply@` and the like no longer count
  as people.
- `taxonomy_setup.py migrate` moves mail to the PARA folders.
- Concurrent API calls no longer share a model at the same time.

### Removed

- The rejected Laya classifier, `config.docker.toml` and the unused Swagger key scheme.
- The `gmail` extra (its packages are always installed) and the unused `faker` and `pendulum`.
- 22 documents about earlier designs, and the labeler and greetings workflows.

## [2.3.1] - 2026-12-07

### Security

- Dependency refresh for the `filelock` and `chromadb` advisories.

## [2.3.0] - 2026-11-01

### Added

- **`POST /api/v1/run` and `GET /api/v1/run/status`.** The API can start `run --provider imap|gmail|all
  [--validate]` in the background (202, 409 if a run is already going, 403 when `allow_move` is off
  and the run is not a dry run) and report the last outcome (`idle|running|ok|error`, times, errors).
  Errors that `run_classification` only logs (IMAP or Gmail connection failures) count as `error`.
  This lets a scheduler such as n8n trigger and check the sort of the container.

### Security

- Full `uv lock --upgrade` refresh; `pyasn1` 0.6.4 → 0.6.5 for GHSA-2qm8-x737-gmw5,
  GHSA-9m75-vc3g-4x39, GHSA-fm9c-5rcf-2q5p and GHSA-mm57-4v3p-rchx.

## [2.2.2] - 2026-10-24

### Security

- **`make vuln` and the Security workflow now actually scan.** `uvx osv-scanner` never resolved
  (osv-scanner is a Go binary, not on PyPI) and `|| true` hid the failure, so no CI run had ever
  scanned `uv.lock`. `make vuln` now runs `osv-scanner scan source --recursive .` and fails on
  findings; fjacquet/ci v1.6.0 installs a pinned, checksum-verified binary in CI.
- Full `uv lock --upgrade` refresh; no open advisory.

## [2.2.1] - 2026-10-24

### Security

- `certifi` → 2026.10.23 for GHSA-6q48-6c7w-9gw2, `opentelemetry-api` → 1.45.1 for GHSA-xcq7-p3pf-p88h, `setuptools` 84.0.0 → 84.2.1 for GHSA-xmj3-9gf7-h52w.
- `filelock` 4.0.4 → 4.2.4 for GHSA-v4x8-3wr5-3wq8 (High), GHSA-9vhv-jxww-xfm5 and GHSA-567q-5qvw-pf92.

### Changed

- Full `uv lock --upgrade` refresh; `laya` moves 0.3.22 → 0.4.14.
- The Security workflow also runs weekly (Monday 04:23 UTC), so new advisories surface without a push.

## [2.2.0] - 2026-10-01

Pass 3 at rest: measured on mail no rule covers, no model reaches 85 % precision, so rules classify and everything else goes to `5-A revoir` (`[mlx] enabled = false`; set it back to `true` to restore nomic + Gemma). The 2.1.0 logistic-regression figures are corrected (#60).

### Added

- `scripts/taxonomy_setup.py harvest`: read-only training corpus for the logistic regression from the category folders (mail whose sender's rule matches its folder, at most 20 per sender); `train` prefers it, capped to `[logreg] per_sender`.

### Changed

- `scripts/eval_embeddings.py logreg` groups folds by domain (by sender on personal domains) and compares training corpora.
- `[logreg]` settings from the domain-grouped evaluation: both thresholds at 1.01 (never), because no threshold reaches 85 % precision on unseen domains (top-1 44.4 %, centroids 34.2 %), and `per_sender` is 10. The harvested corpus gained 2 points of top-1 but classifies no more mail at 85 % than `data/taxonomy_corpus.json` (0 % vs 0 %), so `train` keeps the old corpus. `logreg` mode classifies nothing; the default stays `mlx`.
- `scripts/eval_embeddings.py logreg` now tests only the verified mails whose domain has no domain rule (the only ones that reach Pass 3) and keeps `data/taxonomy_corpus.json` unless the harvested corpus classifies strictly more mails at the target precision.
- `config.toml`: `[mlx] enabled = false` — Pass 3 at rest: rules only, everything else goes to `5-A revoir` (set it back to `true` to restore nomic + Gemma).

### Fixed

- `build` no longer overwrites `data/taxonomy_corpus.json` (the verified test set) with a re-read that lost more than half of it, as happens once legacy folders are migrated.
- The 2.1.0 logistic-regression figures (51.4 % top-1, 85.4 % precision at 20.3 % classified) were inflated: 246 of the 403 test mails come from domains that have a domain rule and never reach Pass 3. On the 157 others, threshold 0.90 gives about 18–25 % classified at 67–71 % precision (small sample).

## [2.1.0] - 2026-10-01

Logistic regression for Pass 3, behind a switch: on unknown senders it finds the right category first 51.4 % of the time (nomic centroids: 37.5 %) and classifies 20.3 % of them at 85.4 % precision, in 0.021 s per mail. The default mode stays `mlx`.

### Added

- `[classifier] mode = "logreg"`: a logistic regression over nomic embeddings alone decides Pass 3 (no Gemma, no centroids), with `[logreg]` thresholds; `scripts/taxonomy_setup.py train` (also run by `build`) fits it and `scripts/eval_embeddings.py logreg` measures it on unknown senders and proposes the thresholds. The default mode stays `mlx` (#59).

## [2.0.0] - 2026-10-01

Taxonomy-only release: the 19-category taxonomy is now the only classification mode, and the legacy modes are removed. A 1.x `config.toml` needs the new `[taxonomy]` section and loses its legacy sections.

### Added

- **User guide** (`docs-site/user-guide.md`): folders, daily routine, archiving, teaching MailTag, bulk review, Gmail specifics
- **Taxonomy** (`[taxonomy]`, the only classification mode): 19 business-sector categories replace the 611 IMAP folders; new mail goes to action folders (`1-A traiter` … `5-A revoir`) and is archived into its category after `archive_after_days` (#36)
- **Learned taxonomy rules** in `db/taxonomy/`: validated senders, senders learned after two nomic/Gemma agreements, business domain rules, and 19 nomic centroids built from verified mail (#38)
- **Taxonomy setup** `scripts/taxonomy_setup.py` (`scan`, `crosscheck`, `build`) and the local Streamlit review page `scripts/taxonomy_review.py` (folder audit, sender review, runtime-learned senders, rule control sample) (#38, #39, #40, #41)
- **Owner's addresses** (`own_addresses`) are never a rule and never learned from (#41)
- **Legacy folder migration**: `taxonomy_setup.py migrate` and `prune`, dry run unless `--apply` (#43)
- **PARA folders**: categories live under `Domaines/`, `Ressources/` and the standard `Archive/`; `taxonomy_setup.py reorganize [--apply]` renames existing folders and merges duplicate system folders (`Archives`, `Junk`, `Deleted Messages`, `Sent Messages`) into Infomaniak's (`Archive`, `Spam`, `Trash`, `Sent`); Pass 1 now reads `Spam`
- **Gmail through the API**: `run --provider gmail` (`GmailApiService`) classifies the Gmail inbox through the Gmail API (OAuth) with the same taxonomy flow as Infomaniak; shared `db/taxonomy/` rules, per-account pending archive, junk label and folder cache (#44, #48)
- **Bulk review of `5-A revoir`**: validated domain rules (`db/taxonomy/validated_domains.json`, never replaced by `build`); `taxonomy_setup.py review-scan --provider imap|gmail` groups review mail by domain or sender with a Gemma suggestion; the review page's stage 5 lets the owner decide per domain or per sender; `taxonomy_setup.py refile-review --provider imap|gmail [--apply]` moves the mail a rule now covers to its category, dry run by default
- **Laya feasibility mode** (`[classifier] mode = "laya"`, optional extra `uv sync --extra laya`): the Laya classifier can replace nomic and Gemma in Pass 3, with per-checkpoint thresholds (inert by default) and `scripts/eval_embeddings.py laya` to measure it. Zero-shot was measured and rejected (13-24 % top-1 against 38.5 % for nomic); the default stays `mlx` (#58)
- **Automatic backups** of `db/taxonomy/*.json` and `db/pending_archive*.json` to `db/backups/` at the start of each `run`

### Changed

- Promos go to the providers' standard `Promotions` folder (was `5-Promos`); the review folder is `5-A revoir` (was `9-A revoir`)
- Domain rules weigh each sender's validated category, else its audited folder category; the review page only shows senders no rule covers (#41)
- `nomic_threshold` set to 0.90 in `config.toml` (#42)
- Gmail OAuth files live in the git-ignored `secrets/` directory (`secrets/credentials.json`, `secrets/token.json`)
- AI classification proposals are written to `logs/proposals.log` (was `proposals.log` at the repository root); the old `CLASSIFICATION_IMPROVEMENTS_SPEC.md` moved to `docs/classification-improvements-spec.md`; the unused `old/` files were removed
- Gmail uses the Gmail API (OAuth) instead of IMAP; Gmail's Promotions category is reused (#48); long fetches log their progress and back off on rate limits (#52, #53, #54)
- The webhook API is taxonomy-only: `/classify-and-move` routes the mail to its action folder and records its pending entry like `run`
- The Docker image runs rules only (no MLX, no litellm): what the rules do not cover goes to `5-A revoir`

### Removed

- Legacy classification modes and their modules, scripts and tests: Pass 2, label-based classification, the classification database, the pass-3 manual matching dump, the metrics module, the folder cache
- The cloud/Ollama path (litellm) and the `MODEL` variable; MLX keeps only what the taxonomy chain uses
- Legacy `config.toml` sections and the taxonomy on/off flag; CLI commands other than `run` and `serve`

### Fixed

- Tests no longer write `test.log` at the repository root
- `TaxonomyStore` shared safely between threads and between `serve` and `run` processes (file lock, operation replay) (#39)
- RFC 2047 encoded sender names decoded; `--validate` leaves the databases untouched (#37)
- Senders are learned only from mails whose move succeeded; `/classify` and `/classify-batch` never learn; `own_addresses` handled in one place, the store (#56)
- `PendingArchive` saves lock and replay, so `serve` and `run` never overwrite each other's entries (#56)
- `--validate` skips database backups; an incomplete `[gmail]` section is reported as a config error

## [1.1.1] - 2026-09-13

### Fixed

- **Version drift**: align `pyproject.toml` (and the locked `uv.lock` entry) with the latest published git tag (`v1.1.0`) so wheels/sdists no longer embed a stale `1.0.1` version

## [1.0.1] - 2026-06-03

### Fixed

- **CI test job**: install the `dev` extra (`uv sync -U --extra dev`) so `pytest-cov` is present; previously `pytest --cov` failed with `unrecognized arguments: --cov` (#17)
- **Config validation**: tolerate unsubstituted `${...}` template placeholders in the IMAP email-format check (mirrors existing `api_base` handling), fixing import-time `ValueError: Invalid email format: ${IMAP_USER}` during test collection when `IMAP_USER` is unset (e.g. in CI)

## [0.3.0] - 2026-04-12

### Added

- **Gemma 4 E4B model** as default MLX LLM, replacing Mistral 7B Instruct v0.3 (see ADR-002)
- Thinking mode suppression for Gemma 4 via `enable_thinking=False` in `apply_chat_template`
- Response parsing strips `<|channel>thought...<channel|>` blocks as safety net
- Config loader helper `_dataclass_from_dict()` to eliminate duplicated defaults
- ADR documentation (`docs/ADR-001-mlx-migration.md`, `docs/ADR-002-gemma4-model-switch.md`)
- Product Requirements Document (`docs/PRD.md`)
- **Batch semantic routing** via `route_batch()` for Signal 5 embeddings
- **Batch IMAP moves** accumulated by category in Pass 3
- **Deferred database writes** with dirty-flag pattern and `flush()` for batch I/O
- **Cached LLM prompt prefix** to avoid rebuilding ~600-900 token category list per call
- **Pass 1→2 header forwarding** to eliminate duplicate IMAP fetch
- **Folder existence caching** in IMAP `batch_move_emails`
- **psutil.Process throttling** (5s interval) for memory metrics
- **Buffered proposal writes** with `flush_proposals()`
- KV cache quantization (`kv_bits=8`) with graceful fallback for unsupported models

### Changed

- Default MLX LLM model: `mlx-community/Mistral-7B-Instruct-v0.3-4bit` → `mlx-community/gemma-4-e4b-it-OptiQ-4bit`
- `llm_max_tokens` reduced from 256 → 128 (JSON classification responses are <80 tokens)
- `FastParseConfig` fields now all have defaults (no required fields), enabling dict unpacking in loader
- Config TOML loader uses `_dataclass_from_dict()` instead of manual `.get()` calls with duplicated defaults
- `config.toml` is now the single source of truth for model names (dataclass defaults are fallbacks only)
- Python target upgraded to 3.13 (requires-python >= 3.13)
- Updated all dependencies via `uv sync -U`
- CLAUDE.md rewritten: corrected signal count (5→6), added MLX Provider section, trimmed stale content
- `classifier.min_count` default reduced from 10 → 5 for faster historical DB matches
- `fast_parse.batch_size` increased from 100 → 500 for larger IMAP batches
- All database mutation methods now use `threading.RLock` for thread safety
- Tests migrated from `unittest.mock` to `pytest-mock` (`mocker` fixture)

### Fixed

- Gemma 4 thinking mode consuming entire token budget before producing JSON output
- JSON regex in `classify()` now handles nested braces correctly
- Broken f-strings in `tasks.py` log messages (Pass 2 count, Top senders)
- `restore_database()` argument order in error recovery tests
- Gmail classification path now flushes proposals and database on completion
- KV cache quantization fallback catches `NotImplementedError` for unsupported model architectures

## [0.2.0] - 2026-01-10

### Added

- **Thread safety** for concurrent email processing (classifier, metrics, IMAP daemon)
- Thread-safe lazy initialization for MLX components with RLock
- Thread-safe AI cache with concurrent read/write protection
- Thread-safe metrics collection with deep copy pattern for consistent reads
- Graceful IMAP daemon thread lifecycle with Event-based shutdown
- Comprehensive integration tests for 3-pass classification workflow
- Error recovery tests for database corruption, network failures, and AI fallback
- Retry logic tests achieving 100% coverage of retry decorator
- Security documentation (`docs/SECURITY.md`) covering authentication, data security, and best practices
- Shared email parsing utilities (`src/mailtag/utils/email_parsing.py`) to eliminate code duplication
- Configuration validation on startup (email format, password, API URLs, thresholds)
- `get_sender_classifications()` public method in `ClassificationDatabase` for proper encapsulation
- **mypy type checking** configured with comprehensive type safety rules

### Changed

- **BREAKING**: Removed insecure fallback configuration - application now fails fast on invalid config
- Retry decorator uses explicit parameters instead of fragile introspection
- Email parsing consolidated from IMAP and Gmail services into shared utility module
- Improved type hints across codebase (config.py, retry.py, imap_service.py, gmail_service.py)
- Configuration validation moved to dedicated `_validate_config()` function
- Application exits with clear error messages on configuration failures

### Fixed

- Linting issues in config.py, gmail_service.py, and test files
- Encapsulation violations where code directly accessed `database.suggestion_db`
- Dependency injection in retry decorator (removed args[0] introspection)
- Duplicate import of `base64` in gmail_service.py
- Mock configuration in test_classification_metrics.py for `get_sender_classifications`

### Security

- **CRITICAL**: Removed fallback config that created insecure default credentials
- Added validation to reject empty passwords and invalid email formats
- Added URL format validation for API endpoints
- Configuration now fails immediately rather than silently using insecure defaults
- Comprehensive security documentation with best practices and recommendations

## [0.1.0] - Initial Release

- 6-signal classification strategy (AMSC): validated DB → server labels → historical DB → domain rules → semantic router → MLX LLM
- Three-pass IMAP processing (headers → domain → AI)
- AI confidence scoring with JSON responses and configurable thresholds
- MLX on-device inference for Apple Silicon (embeddings + LLM)
- Comprehensive metrics tracking (signal hit rates, category distribution, processing times)
- Domain analysis tools for database expansion
- Automatic database backups with rotation (10 most recent)
- Data management CLI (cleanup, consolidation, stats, pruning)
- Gmail OAuth and IMAP authentication
- Dynamic folder-based classification with live IMAP structure
- Email filter generation for server-side rules

---

For detailed changes, see the [commit history](https://github.com/fjacquet/mailtag/commits/main).
