# shellcheck shell=bash
# Releases, pull requests and issues the automation makes are authored by the owner's account (kaizensx), not by
# github-actions[bot]: a pull request opened with the owner's token also runs CI at once, where one opened by the bot
# waits for approval. Source this file in a workflow step that sets:
#
#   OWNER_TOKEN   ${{ secrets.FORM_OPS_TOKEN }}   the owner's fine-grained token (docs/WORKFLOW.md); may be empty
#   BOT_TOKEN     ${{ github.token }}             the workflow's own token
#
#   as_owner CMD [ARGS...]      runs CMD with GH_TOKEN set to OWNER_TOKEN; when that is not set or the command fails
#                               with it (the token does not cover this repository, or lacks the permission), CMD runs
#                               again with BOT_TOKEN. CMD must be safe to repeat. Only for releases and drafts: never
#                               for a commit, a branch or a pull request.
#   owner_only CMD [ARGS...]    runs CMD with GH_TOKEN set to OWNER_TOKEN and nothing else: no fallback to the bot.
#                               Every branch push and pull request uses it, so no commit authored or pushed by
#                               github-actions[bot] reaches dev or main (docs/WORKFLOW.md, "Only kaizensx commits").
#                               Without OWNER_TOKEN it warns and returns 1.
#   git_push REPO BRANCH        pushes BRANCH to github.com/REPO with GH_TOKEN (use it as `owner_only git_push ...`).
#
# Commits the automation makes are authored and committed by kaizensx (git config user.name/user.email, OWNER_GIT
# below), whichever token pushes them.
#
# The owner's token is used only in the steps that source this file; nothing prints a token.

as_owner() {
  if [ -n "${OWNER_TOKEN:-}" ]; then
    if GH_TOKEN="$OWNER_TOKEN" "$@"; then
      return 0
    fi
    echo "::warning::FORM_OPS_TOKEN could not do this in ${GITHUB_REPOSITORY:-this repository}: the workflow's own token does it, so github-actions[bot] is the author (docs/WORKFLOW.md)."
  fi
  GH_TOKEN="$BOT_TOKEN" "$@"
}

owner_only() {
  if [ -z "${OWNER_TOKEN:-}" ]; then
    echo "::warning::FORM_OPS_TOKEN is not set: '$1' is not done (only kaizensx pushes branches and opens pull requests; docs/WORKFLOW.md)."
    return 1
  fi
  GH_TOKEN="$OWNER_TOKEN" "$@"
}

# The owner's identity for commits the automation makes: `owner_git_identity` in the checkout before `git commit`.
owner_git_identity() {
  git config user.name "kaizensx"
  git config user.email "186626266+kaizensx@users.noreply.github.com"
}

git_push() {
  GIT_TERMINAL_PROMPT=0 git push "https://x-access-token:${GH_TOKEN}@github.com/$1.git" "$2"
}
