# TODO

## Git Sync Automation

The knowledge base now has a GitHub remote (`stuboo/urogyn-wiki`). Remote scheduled agents clone from it, so local changes need to be pushed regularly.

### Hook: auto-push after ingest+compile
- [ ] Add a Claude Code hook (`PostToolCall` or similar) that runs `git add -A && git commit -m "ingest: {slug}" && git push` after a successful `/ingest` + `/compile` cycle
- [ ] Alternative: append a `git push` step at the end of `hopper-watch.sh` after each successful drain cycle — simpler, doesn't require hooks infrastructure
- [ ] Decide: push after *every* file, or once at the end of a drain cycle? (Drain cycle = fewer pushes, but remote stays stale longer if a batch is interrupted)

### Hook: auto-pull before interactive sessions
- [ ] Add a Claude Code hook (`PreSession` or startup) that runs `git pull --rebase` to pick up any commits made by remote agents
- [ ] Handle merge conflicts gracefully — remote agent only touches `outputs/`, local ingest touches `sources/` and `wiki/`, so conflicts should be rare

### hopper-watch.sh changes
- [ ] Add `git add -A && git commit -m "auto: ingest batch $(date +%Y-%m-%d)" && git push` after the `drain_hopper` while-loop exits successfully (after "Hopper empty. Done." log line)
- [ ] Add `git pull --rebase` at the top of `drain_hopper()` before processing, so the local repo is current before ingesting
- [ ] Consider: should the commit be per-file or per-batch? Per-batch keeps the git log cleaner

### Remote agent considerations
- [ ] Remote agents commit to main — verify that force-push protection is enabled on the GitHub repo
- [ ] After the April 10 scheduled query runs, pull its changes locally: `git pull`

## Wiki Quality

### Scheduled lint
- [x] Set up a nightly `/lint` run (runs at 3am via local cron)
- [x] Wire lint output to `outputs/lint-report.md` so it's trackable over time

### Coverage tracking
- [ ] After ingesting a batch of PTNS papers (SUmiT, Peters 2013 maintenance data), re-run the query to fill gaps identified in `outputs/query-2026-04-03-ptns-success-rates.md`
- [ ] Track which "Further Questions" from query outputs have been resolved by new ingestions
